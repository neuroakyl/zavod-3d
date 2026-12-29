"""Мини-завод 3D: кирпичики для сцен. Blender (bpy) + Cycles, без браузера и без видеокарты.

Правило одно: каждая сцена это функция scene_xxx(ctx), она строит предметы и задаёт движение.
Движение: animate(obj, fn), где fn(t) отдаёт dict(loc=..., rot=..., scale=...), t в секундах от начала кадра.
Единицы: 1 = примерно 10 см. Камера смотрит вдоль +Y, верх это +Z, пол на Z=0.
"""
import json
import math
import os
import random
import urllib.request

import bpy  # первым: bmesh появляется только после него
import bmesh
from mathutils import Vector

FPS = 24


# ---------- движение ----------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def out(x, p=3):
    return 1 - (1 - clamp(x)) ** p


def spring(t, freq=2.2, damp=5.5):
    """0 -> 1 с лёгким перелётом."""
    if t <= 0:
        return 0.0
    return 1 - math.exp(-damp * t) * math.cos(2 * math.pi * freq * t)


def mix(a, b, k):
    if isinstance(a, (tuple, list)):
        return tuple(x + (y - x) * k for x, y in zip(a, b))
    return a + (b - a) * k


def noise(t, seed=0):
    return (math.sin(t * 1.7 + seed * 12.9) + math.sin(t * 2.9 + seed * 78.2) * 0.6 + math.sin(t * 0.7 + seed * 3.1)) / 2.6


# ---------- сцена ----------
class Ctx:
    def __init__(self, dur, w, h, samples):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.dur, self.frames = dur, max(1, round(dur * FPS))
        self.anims, self.per_frame = [], []
        self.metki, self.geroi = [], []
        s = self.scene = bpy.context.scene
        s.render.engine = 'CYCLES'
        s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = w, h, 100
        s.render.fps = FPS
        s.frame_start, s.frame_end = 1, self.frames
        s.render.use_persistent_data = True
        s.render.image_settings.file_format = 'PNG'
        s.render.image_settings.compression = 10
        c = s.cycles
        c.device = 'CPU'
        c.samples = samples
        c.use_adaptive_sampling = True
        c.adaptive_threshold = 0.03
        c.use_denoising = True
        c.denoiser = 'OPENIMAGEDENOISE'
        c.denoising_prefilter = 'FAST'
        c.denoising_quality = 'HIGH'
        c.caustics_reflective = c.caustics_refractive = False
        c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 7, 1, 2
        c.transmission_bounces, c.transparent_max_bounces, c.volume_bounces = 7, 8, 0
        c.sample_clamp_indirect = 4
        c.sample_clamp_direct = 12
        c.seed = 7
        c.use_light_tree = False  # при 4-6 лампах без дерева света почти вдвое быстрее
        if os.environ.get('ZAVOD_POTOKI'):  # проверка на ноутбуке «как в облаке»: столько же ядер, сколько у облачной машины (4)
            s.render.threads_mode = 'FIXED'
            s.render.threads = int(os.environ['ZAVOD_POTOKI'])
        s.view_settings.view_transform = 'Khronos PBR Neutral'  # сочные цвета, как в рекламе
        w_ = bpy.data.worlds.new('мир')
        s.world = w_
        w_.use_nodes = True
        self.world(0.05, (1, 1, 1))
        self.cam = bpy.data.objects.new('камера', bpy.data.cameras.new('камера'))
        s.collection.objects.link(self.cam)
        s.camera = self.cam
        self.cam.data.lens = 60
        self.cam.data.sensor_fit = 'VERTICAL'
        self.cam.data.sensor_height = 36

    def world(self, strength, color):
        bg = self.scene.world.node_tree.nodes['Background']
        bg.inputs[0].default_value = (*color, 1)
        bg.inputs[1].default_value = strength

    def look(self, val):
        self.scene.view_settings.exposure = val

    def camera(self, fn, lens=None, focus=None, fstop=2.8):
        """fn(t) -> (откуда, куда). focus: расстояние или None (глубины резкости нет)."""
        if lens:
            self.cam.data.lens = lens

        def f(t):
            pos, to = Vector(fn(t)[0]), Vector(fn(t)[1])
            return dict(loc=pos, rot=(to - pos).to_track_quat('-Z', 'Y').to_euler())
        self.animate(self.cam, f)
        if focus:
            self.cam.data.dof.use_dof = True
            self.cam.data.dof.focus_distance = focus
            self.cam.data.dof.aperture_fstop = fstop / 10

    def animate(self, obj, fn):
        self.anims.append((obj, fn))
        return obj

    def add(self, obj):
        self.scene.collection.objects.link(obj)
        return obj

    def metka(self, text, gde, sdvig=(0, -220), t0=0.3, cvet=(255, 255, 255), size=58):
        """Подпись с выноской к предмету. gde: точка (x, y, z), объект или fn(t) -> точка. sdvig: куда от точки поставить плашку,
        в пикселях экрана 1080x1920 (минус по второму числу = выше). Плашку рисует монтаж поверх кадра: она всегда читается."""
        self.metki.append((text, gde, sdvig, t0, cvet, size))

    def geroy(self, obj, name='герой'):
        """Главный предмет (или группа): проверка кадров скажет, если он обрезан краем или залез под титры."""
        self.geroi.append((obj, name))

    def ekran(self, p):
        """Где точка мира окажется на экране 1080x1920: (x, y, перед камерой ли)."""
        from bpy_extras.object_utils import world_to_camera_view
        v = world_to_camera_view(self.scene, self.cam, Vector(p))
        return v.x * 1080, (1 - v.y) * 1920, v.z > 0

    def _mesta(self, t):
        res = dict(metki=[], geroi=[])
        for text, gde, sd, t0, cvet, size in self.metki:
            p = gde(t) if callable(gde) else gde.matrix_world.translation if hasattr(gde, 'matrix_world') else gde
            x, y, ok = self.ekran(p)
            res['metki'].append(dict(text=text, x=x, y=y, dx=sd[0], dy=sd[1], t0=t0, cvet=cvet, size=size, vidno=bool(ok and 0 <= x <= 1080 and 0 <= y <= 1920)))
        for obj, name in self.geroi:
            pts = []
            for o in [obj, *obj.children_recursive]:
                if o.type == 'MESH' and not o.hide_render:
                    pts += [self.ekran(o.matrix_world @ Vector(b)) for b in o.bound_box]
            if pts:
                xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                res['geroi'].append(dict(name=name, x0=min(xs), y0=min(ys), x1=max(xs), y1=max(ys)))
        return res

    def bake(self, blur=False):
        self.scene.render.use_motion_blur = blur
        self.scene.render.motion_blur_shutter = 0.22
        for obj, fn in self.anims:
            if obj.rotation_mode != 'ZYX':      # 'ZYX' ставят сами: вращение вокруг себя при постоянном наклоне
                obj.rotation_mode = 'XYZ'
            for f in range(0, self.frames + 2):
                r = fn(f / FPS)
                if 'loc' in r:
                    obj.location = r['loc']
                    obj.keyframe_insert('location', frame=f + 1)
                if 'rot' in r:
                    obj.rotation_euler = r['rot']
                    obj.keyframe_insert('rotation_euler', frame=f + 1)
                if 'scale' in r:
                    k = r['scale']
                    k = (k, k, k) if isinstance(k, (int, float)) else k
                    obj.scale = [max(1e-4, x) for x in k]
                    obj.keyframe_insert('scale', frame=f + 1)

    def render(self, frame, path):
        self.scene.frame_set(frame + 1)
        for fn in self.per_frame:
            fn(frame / FPS)
        if self.metki or self.geroi:
            bpy.context.view_layer.update()
            with open(path.split('.png')[0] + '.json', 'w') as f:
                json.dump(self._mesta(frame / FPS), f)
        self.scene.render.filepath = path
        bpy.ops.render.render(write_still=True)


# ---------- материалы ----------
def _mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree, m.node_tree.nodes['Principled BSDF']


def _shadow_through(nt, shader_node, tint=(1, 1, 1), k=0.85):
    """Стекло не должно отбрасывать чёрную тень: для лучей тени оно почти прозрачное."""
    n, l = nt.nodes, nt.links
    lp, tr, mx = n.new('ShaderNodeLightPath'), n.new('ShaderNodeBsdfTransparent'), n.new('ShaderNodeMixShader')
    tr.inputs[0].default_value = (*[c * k for c in tint], 1)
    l.new(lp.outputs['Is Shadow Ray'], mx.inputs[0])
    l.new(shader_node.outputs[0], mx.inputs[1])
    l.new(tr.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], n['Material Output'].inputs['Surface'])


def solid(color, rough=0.4, metal=0.0, coat=0.0, bump=0.0, bump_scale=60, emit=0.0):
    m, nt, b = _mat('цвет')
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Coat Roughness'].default_value = 0.08
    if emit:
        b.inputs['Emission Color'].default_value = (*color, 1)
        b.inputs['Emission Strength'].default_value = emit
    if bump:
        nz, bp = nt.nodes.new('ShaderNodeTexNoise'), nt.nodes.new('ShaderNodeBump')
        nz.inputs['Scale'].default_value = bump_scale
        bp.inputs['Strength'].default_value = bump
        nt.links.new(nz.outputs[0], bp.inputs['Height'])
        nt.links.new(bp.outputs[0], b.inputs['Normal'])
    return m


def svet_mat(color, sila=1.0):
    """Ровный цвет, на который не влияют лампы (sila=0: полностью чёрный)."""
    m, nt, b = _mat('ровный')
    b.inputs['Base Color'].default_value = (0, 0, 0, 1)
    b.inputs['Roughness'].default_value, b.inputs['Specular IOR Level'].default_value = 1, 0
    b.inputs['Emission Color'].default_value, b.inputs['Emission Strength'].default_value = (*color, 1), sila
    return m


def glass(tint=(1, 1, 1), rough=0.0, ior=1.45):
    m, nt, b = _mat('стекло')
    b.inputs['Base Color'].default_value = (*tint, 1)
    b.inputs['Transmission Weight'].default_value = 1
    b.inputs['Roughness'].default_value = rough
    b.inputs['IOR'].default_value = ior
    _shadow_through(nt, b, tint)
    return m


def liquid(color=(1.0, 0.45, 0.04), density=0.6, ior=1.4, glow=0.0, body=0.0):
    """Жидкость: прозрачная, цвет набирает толщиной. body 0..1: сколько своего цвета видно на любом фоне (мёд 0.4, вода 0)."""
    m, nt, b = _mat('жидкость')
    b.inputs['Base Color'].default_value = (*mix((1, 1, 1), color, min(1, body * 2)), 1)
    b.inputs['Transmission Weight'].default_value = 1 - body
    b.inputs['Roughness'].default_value = 0.03
    b.inputs['IOR'].default_value = ior
    if glow:
        b.inputs['Emission Color'].default_value = (*color, 1)
        b.inputs['Emission Strength'].default_value = glow
    if density:
        ab = nt.nodes.new('ShaderNodeVolumeAbsorption')
        ab.inputs['Color'].default_value = (*color, 1)
        ab.inputs['Density'].default_value = density
        nt.links.new(ab.outputs[0], nt.nodes['Material Output'].inputs['Volume'])
    _shadow_through(nt, b, color)
    return m


def by_height(low, high, z, soft=0.4, rough=0.85, jag=1.2, scale=0.9):
    """Цвет меняется по высоте с неровной границей (снег на горе, пена, песок)."""
    m, nt, b = _mat('по высоте')
    n, l = nt.nodes, nt.links
    ge, sp, nz, ad, mu, mr, mx = (n.new(x) for x in ('ShaderNodeNewGeometry', 'ShaderNodeSeparateXYZ', 'ShaderNodeTexNoise', 'ShaderNodeMath', 'ShaderNodeMath', 'ShaderNodeMapRange', 'ShaderNodeMixRGB'))
    nz.inputs['Scale'].default_value = scale
    nz.inputs['Detail'].default_value = 4
    mu.operation = 'MULTIPLY'
    mu.inputs[1].default_value = jag * 2
    mr.inputs['From Min'].default_value, mr.inputs['From Max'].default_value = z + jag - soft, z + jag + soft
    mx.inputs[1].default_value, mx.inputs[2].default_value = (*low, 1), (*high, 1)
    l.new(ge.outputs['Position'], sp.inputs[0])
    l.new(ge.outputs['Position'], nz.inputs['Vector'])
    l.new(nz.outputs[0], mu.inputs[0])
    l.new(sp.outputs[2], ad.inputs[0])
    l.new(mu.outputs[0], ad.inputs[1])
    l.new(ad.outputs[0], mr.inputs['Value'])
    l.new(mr.outputs[0], mx.inputs[0])
    l.new(mx.outputs[0], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    return m


def picture(path, rough=0.45, coat=0.3, svetit=0.0):
    """Картинка (этикетка, экран, логотип) по UV. svetit=.55: светится своим цветом (вывеска, экран ночью)."""
    m, nt, b = _mat('картинка')
    tx = nt.nodes.new('ShaderNodeTexImage')
    tx.image = bpy.data.images.load(path)
    nt.links.new(tx.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat
    if svetit:
        nt.links.new(tx.outputs['Color'], b.inputs['Emission Color'])
        b.inputs['Emission Strength'].default_value = svetit
    return m


def wood():
    m, nt, b = _mat('дерево')
    n, l = nt.nodes, nt.links
    tc, mp, nz, cr = (n.new(x) for x in ('ShaderNodeTexCoord', 'ShaderNodeMapping', 'ShaderNodeTexNoise', 'ShaderNodeValToRGB'))
    mp.inputs['Scale'].default_value = (5, 5, 0.7)
    nz.inputs['Scale'].default_value = 3
    nz.inputs['Detail'].default_value = 5
    cr.color_ramp.elements[0].color, cr.color_ramp.elements[1].color = (0.42, 0.20, 0.07, 1), (0.66, 0.38, 0.16, 1)
    cr.color_ramp.elements[0].position, cr.color_ramp.elements[1].position = 0.32, 0.68
    l.new(tc.outputs['Object'], mp.inputs[0])
    l.new(mp.outputs[0], nz.inputs['Vector'])
    l.new(nz.outputs[0], cr.inputs[0])
    l.new(cr.outputs[0], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.5
    return m


# ---------- формы ----------
def mesh_obj(ctx, name, verts, faces, mat=None, smooth=True, uvs=None, subdiv=0):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if uvs:
        lay = me.uv_layers.new()
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                lay.data[li].uv = uvs[vi]
    me.validate()
    if smooth:
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    o = bpy.data.objects.new(name, me)
    if mat:
        me.materials.append(mat)
    if subdiv:
        md = o.modifiers.new('гладко', 'SUBSURF')
        md.levels = md.render_levels = subdiv
    return ctx.add(o)


def lathe(ctx, name, profile, mat, seg=72, wobble=None, close=False, arc=None, uv=False):
    """Тело вращения: profile = [(радиус, высота), ...]. Так делаются банки, бутылки, крышки, кружки."""
    arc_full = arc is None
    n = seg if arc_full else seg + 1
    verts, faces, uvs = [], [], []
    zs = [p[1] for p in profile]
    z0, z1 = min(zs), max(zs)
    for r, z in profile:
        for i in range(n):
            a = (2 * math.pi if arc_full else arc) * i / seg - (0 if arc_full else arc / 2) - math.pi / 2
            rr = r + (wobble(a, z) if wobble else 0)
            verts.append((rr * math.cos(a), rr * math.sin(a), z))
            uvs.append((i / seg, (z - z0) / max(1e-6, z1 - z0)))
    m = len(profile)
    rows = m if close else m - 1
    for j in range(rows):
        for i in range(seg if not arc_full else n):
            a, b = j * n + i, j * n + (i + 1) % n
            c, d = ((j + 1) % m) * n + (i + 1) % n, ((j + 1) % m) * n + i
            faces.append((a, b, c, d))
    o = mesh_obj(ctx, name, verts, faces, mat, uvs=uvs if uv else None)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    if not uv:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    return o


def smooth_profile(pts, k=6):
    """Сгладить профиль сплайном: из нескольких точек получается плавный силуэт."""
    out_ = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = pts[max(0, i - 1)], pts[i], pts[i + 1], pts[min(len(pts) - 1, i + 2)]
        for s in range(k):
            t = s / k
            out_.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(p0, p1, p2, p3)))
    out_.append(pts[-1])
    return out_


def box(ctx, size, mat, bevel=0.05, name='коробка', seg=4):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=seg, profile=0.5, affect='EDGES')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.materials.append(mat)
    return ctx.add(bpy.data.objects.new(name, me))


def ball(ctx, r, mat, name='шар', squash=1.0, sub=3):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    for v in bm.verts:
        v.co.z *= squash
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.materials.append(mat)
    return ctx.add(bpy.data.objects.new(name, me))


def plane_picture(ctx, w, h, mat, name='экран'):
    return mesh_obj(ctx, name, [(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)],
                    [(0, 1, 2, 3)], mat, smooth=False, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])


def group(ctx, *objs, name='группа'):
    e = ctx.add(bpy.data.objects.new(name, None))
    for o in objs:
        if isinstance(o, (list, tuple)):
            for x in o:
                x.parent = e
        else:
            o.parent = e
    return e


def copy(ctx, obj):
    """Лёгкая копия: делит с оригиналом форму и материал, памяти почти не ест."""
    return ctx.add(bpy.data.objects.new(obj.name, obj.data))


def tube(ctx, pts, radii, mat, seg=14, name='струя'):
    """Трубка по точкам (струя, провод, лента). Радиус свой в каждой точке."""
    verts, faces = [], []
    pts = [Vector(p) for p in pts]
    up = Vector((0, 1, 0))
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        x = d.cross(up).normalized() if abs(d.dot(up)) < 0.98 else d.cross(Vector((1, 0, 0))).normalized()
        y = d.cross(x).normalized()
        for k in range(seg):
            a = 2 * math.pi * k / seg
            verts.append(p + (x * math.cos(a) + y * math.sin(a)) * radii[i])
    for i in range(len(pts) - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            faces.append((a, b, b + seg, a + seg))
    faces.append(tuple(range(seg))[::-1])
    faces.append(tuple(range((len(pts) - 1) * seg, len(pts) * seg)))
    o = mesh_obj(ctx, name, verts, faces, mat)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    return o


# ---------- студия ----------
def backdrop(ctx, inner, outer, y=9, center=(0.5, 0.52), size=0.26, strength=1.0, wh=(26, 30), z=6):
    """Светящийся фон с пятном за предметом (как в рекламе)."""
    m = bpy.data.materials.new('фон')
    m.use_nodes = True
    nt = m.node_tree
    n, l = nt.nodes, nt.links
    n.clear()
    tc, mp, gr, cr, em, o_ = (n.new(x) for x in ('ShaderNodeTexCoord', 'ShaderNodeMapping', 'ShaderNodeTexGradient', 'ShaderNodeValToRGB', 'ShaderNodeEmission', 'ShaderNodeOutputMaterial'))
    gr.gradient_type = 'SPHERICAL'
    mp.vector_type = 'TEXTURE'
    mp.inputs['Location'].default_value = (center[0], center[1], 0)
    mp.inputs['Scale'].default_value = (size * wh[1] / wh[0], size, 1)
    cr.color_ramp.interpolation = 'EASE'
    cr.color_ramp.elements[0].color, cr.color_ramp.elements[1].color = (*outer, 1), (*inner, 1)
    cr.color_ramp.elements[1].position = 0.95
    em.inputs[1].default_value = strength
    l.new(tc.outputs['UV'], mp.inputs[0])
    l.new(mp.outputs[0], gr.inputs[0])
    l.new(gr.outputs['Fac'], cr.inputs[0])
    l.new(cr.outputs[0], em.inputs[0])
    l.new(em.outputs[0], o_.inputs[0])
    o = plane_picture(ctx, wh[0], wh[1], m, 'фон')
    o.location = (0, y, z)
    o['zadnik'] = 1
    return o


def wet_floor(ctx, color, rough=0.07, ripple=0.045, size=40, tayot=(1.5, 7.5)):
    """Мокрый глянцевый пол с отражением. Вдали растворяется в фоне (tayot: от какого y до какого), поэтому резкой линии горизонта нет.
    Хочешь воду с рябью: ripple=.12. Хочешь видимый горизонт: tayot=None."""
    m, nt, b = _mat('пол')
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = 0.6
    b.inputs['Coat Roughness'].default_value = 0.03
    tc, nz, bp = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeTexNoise'), nt.nodes.new('ShaderNodeBump')
    nz.inputs['Scale'].default_value = 1.6
    nz.inputs['Detail'].default_value = 3
    bp.inputs['Strength'].default_value = ripple
    bp.inputs['Distance'].default_value = 0.25
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    nt.links.new(nz.outputs[0], bp.inputs['Height'])
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(bp.outputs[0], b.inputs['Coat Normal'])
    if tayot:
        geo, sep, mr = (nt.nodes.new('ShaderNode' + x) for x in ('NewGeometry', 'SeparateXYZ', 'MapRange'))
        mr.interpolation_type = 'SMOOTHERSTEP'
        mr.inputs['From Min'].default_value, mr.inputs['From Max'].default_value = tayot
        mr.inputs['To Min'].default_value, mr.inputs['To Max'].default_value = 1, 0
        nt.links.new(geo.outputs['Position'], sep.inputs[0])
        nt.links.new(sep.outputs['Y'], mr.inputs['Value'])
        nt.links.new(mr.outputs[0], b.inputs['Alpha'])
    s = size / 2
    return mesh_obj(ctx, 'пол', [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [(0, 1, 2, 3)], m, smooth=False)


def lamp(ctx, pos, to, size, power, color=(1, 1, 1), shape='RECTANGLE', camera=False):
    d = bpy.data.lights.new('свет', 'AREA')
    d.shape, d.energy, d.color = shape, power, color
    d.size, d.size_y = size if isinstance(size, (tuple, list)) else (size, size)
    o = ctx.add(bpy.data.objects.new('свет', d))
    o.location = pos
    o.rotation_euler = (Vector(to) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    o.visible_camera = camera
    return o


def product_light(ctx, h=2.2, key=420, rim=380, back=260, warm=(1, 0.93, 0.82), cool=(1, 1, 1)):
    """Свет для предмета: две длинные полосы по бокам (блики на стекле), верх и контровой."""
    c = (0, 0, h)
    lamp(ctx, (-5.2, -2.2, h + 1), c, (1.1, 7), rim, cool)
    lamp(ctx, (5.0, -1.2, h + 1), c, (0.8, 7), rim * 0.8, cool)
    lamp(ctx, (-1.2, -7.5, h + 5), c, (4, 3), key, warm)
    lamp(ctx, (0.5, 4.5, h + 5.5), c, (6, 2), back, cool)


# ---------- готовые предметы ----------
def jar(ctx, fluid, label=None, lid=(0.93, 0.62, 0.12), level=0.86, seg=96):
    """Стеклянная банка с жидкостью, крышкой и этикеткой. Высота около 3."""
    g = glass((0.97, 1.0, 0.98))
    outer = smooth_profile([(0.0, 0.02), (0.75, 0.0), (1.02, 0.05), (1.14, 0.26), (1.15, 0.8), (1.15, 1.9), (1.10, 2.16), (0.93, 2.38), (0.88, 2.46), (0.88, 2.78)], 5)
    inner = smooth_profile([(0.80, 2.78), (0.80, 2.46), (0.85, 2.34), (1.02, 2.12), (1.07, 1.88), (1.07, 0.8), (1.05, 0.34), (0.94, 0.19), (0.7, 0.16), (0.0, 0.16)], 5)
    body = lathe(ctx, 'банка', outer + inner, g, seg)
    top = 0.16 + (2.32 - 0.16) * level
    ins = [p for p in reversed(inner) if p[1] <= top]
    fl = lathe(ctx, 'внутри', [(max(0, r + 0.006), z - 0.004) for r, z in ins] + [(ins[-1][0] + 0.006, top), (ins[-1][0] - 0.05, top - 0.012), (0, top - 0.015)], fluid, seg)
    lm = solid(lid, 0.28, 0.9, 0.2)
    cap = lathe(ctx, 'крышка', smooth_profile([(0, 3.02), (0.86, 3.02), (0.96, 2.99), (0.985, 2.92), (0.985, 2.60), (1.0, 2.56), (0.96, 2.53), (0.9, 2.53)], 4), lm, 120,
                wobble=lambda a, z: 0.008 * math.cos(a * 60) if 2.62 < z < 2.9 else 0)
    parts = [body, fl, cap]
    if label:
        parts.append(lathe(ctx, 'этикетка', [(1.158, 0.55 + 1.2 * i / 6) for i in range(7)], picture(label), 64, arc=math.radians(205), uv=True))
    return group(ctx, parts, name='банка')


def bottle(ctx, fluid, label=None, cap=(0.05, 0.1, 0.6), seg=96):
    """Пластиковая бутылка с талией. Высота около 4."""
    g = glass((0.98, 1, 1), ior=1.3)
    pts = [(0.0, 0.08), (0.55, 0.0), (0.78, 0.06), (0.84, 0.3), (0.80, 0.62), (0.84, 0.95), (0.74, 1.35), (0.84, 1.75), (0.86, 2.0), (0.86, 2.75), (0.78, 3.05), (0.5, 3.35), (0.36, 3.5), (0.35, 3.72)]
    outer = smooth_profile(pts, 5)
    inner = [(max(0, r - 0.03), z + 0.03) for r, z in reversed(outer)]
    body = lathe(ctx, 'бутылка', outer + inner, g, seg)
    top = 3.12
    ins = [(r, z) for r, z in reversed(inner) if z <= top]
    fl = lathe(ctx, 'внутри', [(max(0, r + 0.004), z - 0.003) for r, z in ins] + [(0, top)], fluid, seg)
    cp = lathe(ctx, 'крышка', smooth_profile([(0, 4.0), (0.40, 4.0), (0.45, 3.96), (0.46, 3.6), (0.42, 3.58)], 4), solid(cap, 0.35, 0, 0.3), 120, wobble=lambda a, z: 0.008 * math.cos(a * 48) if z < 3.95 else 0)
    parts = [body, fl, cp]
    if label:
        parts.append(lathe(ctx, 'этикетка', [(0.868, 1.95 + 0.85 * i / 4) for i in range(5)], picture(label), 64, arc=math.radians(230), uv=True))
    return group(ctx, parts, name='бутылка')


def can(ctx, label, seg=96):
    """Алюминиевая банка напитка. Высота около 2.6."""
    al = solid((0.86, 0.87, 0.89), 0.22, 1.0)
    prof = smooth_profile([(0, 0.08), (0.5, 0.1), (0.56, 0.0), (0.62, 0.02), (0.74, 0.18), (0.75, 0.3)], 4)
    a = lathe(ctx, 'дно', prof, al, seg)
    b = lathe(ctx, 'верх', smooth_profile([(0.75, 2.2), (0.73, 2.34), (0.62, 2.5), (0.60, 2.56), (0.635, 2.6), (0.60, 2.62), (0.57, 2.54), (0, 2.54)], 4), al, seg)
    m = picture(label, 0.25, 0.4)
    c = lathe(ctx, 'рисунок', [(0.75, 0.3 + 1.9 * i / 6) for i in range(7)], m, seg - 1, arc=2 * math.pi, uv=True)
    return group(ctx, a, b, c, name='банка напитка')


def phone(ctx, screen, body=(0.12, 0.12, 0.14)):
    """Телефон с картинкой на экране. Высота около 3."""
    b = box(ctx, (1.46, 0.15, 3.0), solid(body, 0.25, 0.9), 0.07)
    m, nt, p = _mat('экран')
    tx = nt.nodes.new('ShaderNodeTexImage')
    tx.image = bpy.data.images.load(screen)
    p.inputs['Base Color'].default_value = (0, 0, 0, 1)
    p.inputs['Roughness'].default_value = 0.06
    nt.links.new(tx.outputs['Color'], p.inputs['Emission Color'])
    p.inputs['Emission Strength'].default_value = 1.0
    s = plane_picture(ctx, 1.34, 2.86, m)
    s.location = (0, -0.0765, 0)
    return group(ctx, b, s, name='телефон')


def flakon(ctx, fluid, label=None, w=2.0, h=2.3, d=.85, level=.80, metall=(.83, .55, .20), kolpachok=True):
    """Прямоугольный стеклянный флакон (духи, масло): толстые стенки, жидкость внутри, плоская этикетка, распылитель, колпачок.
    label: картинка 1.35 к 1 (например, et.label(..., size=(1350, 1000), tw=.8)). kolpachok=False: виден распылитель, сопло смотрит вправо
    на высоте h + .42. Вся высота с колпачком около h + 1.05."""
    g, st = glass((.98, 1, 1)), .11
    zc = h / 2
    outer = box(ctx, (w, d, h), g, .16, 'флакон', 6)
    inner = box(ctx, (w - 2 * st, d - 2 * st, h - .30), g, .10, 'полость', 5)
    inner.data.flip_normals()
    outer.location = (0, 0, zc)
    inner.location = (0, 0, zc + .04)
    zh = (h - .30) * level
    f = box(ctx, (w - 2 * st + .012, d - 2 * st + .012, zh), fluid, .10, 'жидкость', 5)
    f.location = (0, 0, zc + .04 - (h - .30) / 2 + zh / 2 - .006)
    m = solid(metall, .22, 1.0)
    parts = [outer, inner, f, lathe(ctx, 'шейка', smooth_profile([(0, h - .02), (.30, h - .02), (.34, h + .03), (.34, h + .10), (.25, h + .15), (.24, h + .24), (0, h + .24)], 4), m)]
    if kolpachok:
        cap = box(ctx, (.92, .74, .82), m, .07, 'колпачок')
        cap.location = (0, 0, h + .62)
        parts.append(cap)
    else:
        parts.append(lathe(ctx, 'распылитель', smooth_profile([(0, h + .24), (.20, h + .24), (.21, h + .28), (.21, h + .52), (.18, h + .57), (0, h + .57)], 4), m))
        n = tube(ctx, [(.18, 0, h + .42), (.25, 0, h + .42)], [.045, .035], solid((.05, .04, .03), .3), 14, 'сопло')
        parts.append(n)
    if label:
        lw = w * .66
        p = plane_picture(ctx, lw, lw / 1.35, picture(label), 'этикетка')
        p.location = (0, -d / 2 - .006, h * .43)
        parts.append(p)
    return group(ctx, parts, name='флакон')


def stakan(ctx, label=None, kryshka=True, napitok=None, bumaga=(.86, .80, .70), manzheta=(.042, .012, .004), cvet_kryshki=(.025, .014, .010)):
    """Бумажный стакан с собой (кофе, чай), высота 3.4 с крышкой, верх шире низа. label: картинка манжеты, широкая, рисунок по центру:
    et.label('m.png', 'ТАН', 'КОФЕЙНЯ', фон, основной, акцент, size=(2100, 760), tw=.30). kryshka=False и napitok=solid((.36, .13, .025), .3):
    открытый, сверху видно напиток на высоте 2.92 (радиус 1.03). Крышка отдельно: stakan_kryshka(ctx)."""
    rz = lambda z: .78 + .32 * z / 3.0
    prof = [(0, 0), (rz(0) - .05, 0), (rz(0), .05)] + [(rz(z), z) for z in (.7, 1.5, 2.3, 3.0)] + [(1.14, 3.01), (1.15, 3.06), (1.10, 3.09), (1.04, 3.05)]
    prof += [(rz(z) - .06, z) for z in (2.9, 2.2, 1.4, .6, .12)] + [(0, .12)]
    parts = [lathe(ctx, 'стакан', prof, solid(bumaga, .55), 96)]
    parts.append(lathe(ctx, 'манжета', [(rz(z) + .012, z) for z in (.75, 1.45, 2.2)], solid(manzheta, .7), 96))
    if label:
        parts.append(lathe(ctx, 'рисунок', [(rz(.75 + 1.45 * i / 6) + .025, .75 + 1.45 * i / 6) for i in range(7)], picture(label, .6, .1), 72, arc=math.radians(210), uv=True))
    if napitok:
        parts.append(lathe(ctx, 'напиток', [(rz(2.92) - .065, 2.87), (rz(2.92) - .11, 2.92), (0, 2.92)], napitok, 96))
    if kryshka:
        parts.append(stakan_kryshka(ctx, cvet_kryshki))
    return group(ctx, parts, name='стакан')


def stakan_kryshka(ctx, color=(.025, .014, .010)):
    """Крышка к stakan. Стоит на месте при loc=(0, 0, 0) стакана, для «щёлк» опускай её сверху."""
    return lathe(ctx, 'крышка', [(0, 3.40), (.60, 3.40), (.68, 3.46), (.80, 3.46), (.86, 3.36), (.90, 3.27), (1.10, 3.24), (1.18, 3.18), (1.19, 3.00), (1.14, 2.98), (1.13, 3.04)], solid(color, .28, 0, .5), 96)


def nalit(ctx, mat, otkuda, kuda, t0=.3, t1=2.1, r=.085):
    """Струя льётся дугой из точки otkuda (носик) в точку kuda (поверхность) с t0 до t1, сверху толще, снизу тоньше, живая."""
    n, sg = 30, 14
    a, b = Vector(otkuda), Vector(kuda)
    o = tube(ctx, [b + Vector((0, 0, i * .03)) for i in range(n)], [r] * n, mat, sg, 'струя')

    def f(t):
        rost, konec = out((t - t0) / .3, 2), max(0, (t - t1) / .3)
        o.hide_render = t < t0 + .01 or konec >= 1
        co = []
        for i in range(n):
            u = konec + (rost - konec) * i / (n - 1)
            p = a + (b - a) * u
            z = a.z + (b.z - a.z) * u ** 1.7
            q = r * (1 - .4 * u) * (1 + .06 * math.sin(u * 16 - t * 22))
            for k in range(sg):
                w = 2 * math.pi * k / sg
                co += [p.x + .02 * math.sin(u * 9 - t * 12) * u + q * math.cos(w), p.y - q * math.sin(w), z]
        o.data.vertices.foreach_set('co', co)
        o.data.update()
    ctx.per_frame.append(f)
    return o


def podium(ctx, r=1.7, h=0.35, color=(0.9, 0.55, 0.1), rough=0.25):
    return lathe(ctx, 'подиум', smooth_profile([(0, h), (r - 0.06, h), (r, h - 0.05), (r, 0.0)], 4), solid(color, rough, 0, 0.4), 128)


def flower(ctx, petals=(1, 1, 1), heart=(1.0, 0.62, 0.03), n=14, r=0.42, seed=1):
    """Ромашка одним предметом (копируй через copy)."""
    rnd = random.Random(seed)
    verts, faces, mats = [], [], []
    for k in range(n):
        a, ln, wd, lift = 2 * math.pi * k / n + rnd.uniform(-.06, .06), r * rnd.uniform(.88, 1.05), r * 0.2, rnd.uniform(.04, .16)
        b0 = len(verts)
        for j in range(6):
            u = j / 5
            w = wd * math.sin(math.pi * (0.12 + 0.83 * u)) ** 0.7
            for side in (-1, 0, 1):
                x, y = ln * (0.18 + 0.82 * u), side * w * 0.5
                z = lift * u - 0.12 * u * u * r + (0 if side else 0.018)
                verts.append((x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z))
        for j in range(5):
            for s in range(2):
                q = b0 + j * 3 + s
                faces.append((q, q + 3, q + 4, q + 1))
                mats.append(0)
    b0 = len(verts)
    for j in range(6):
        ph = math.pi / 2 * j / 5
        for i in range(16):
            a = 2 * math.pi * i / 16
            verts.append((r * .25 * math.cos(ph) * math.cos(a), r * .25 * math.cos(ph) * math.sin(a), r * .2 * math.sin(ph)))
    for j in range(5):
        for i in range(16):
            faces.append((b0 + j * 16 + i, b0 + j * 16 + (i + 1) % 16, b0 + (j + 1) * 16 + (i + 1) % 16, b0 + (j + 1) * 16 + i))
            mats.append(1)
    o = mesh_obj(ctx, 'цветок', verts, faces, solid(petals, 0.55))
    o.data.materials.append(solid(heart, 0.7, bump=0.5, bump_scale=30))
    o.data.polygons.foreach_set('material_index', mats)
    return o


def grass(ctx, n=900, area=2.2, h=(0.5, 1.2), color=(0.10, 0.32, 0.03), seed=3):
    """Пучок травы одним предметом (копируй через copy)."""
    rnd = random.Random(seed)
    verts, faces = [], []
    for _ in range(n):
        x, y = rnd.uniform(-area, area), rnd.uniform(-area, area)
        a, hh, w, bend = rnd.uniform(0, 6.28), rnd.uniform(*h), rnd.uniform(.012, .028), rnd.uniform(.05, .4)
        dx, dy, b0 = math.cos(a), math.sin(a), len(verts)
        for j in range(4):
            u = j / 3
            ww = w * (1 - u ** 2)
            cx, cy, cz = x + dx * bend * u * u * hh, y + dy * bend * u * u * hh, hh * u
            verts += [(cx - dy * ww, cy + dx * ww, cz), (cx + dy * ww, cy - dx * ww, cz)]
        for j in range(3):
            q = b0 + j * 2
            faces.append((q, q + 1, q + 3, q + 2))
    m = solid(color, 0.5)
    return mesh_obj(ctx, 'трава', verts, faces, m)


def splash(ctx, mat, at=0.0, r0=1.2, h=1.5, spikes=17, seed=2, z=0.0, life=1.15):
    """Корона брызг вокруг упавшего предмета. Форма пересчитывается каждый кадр."""
    rnd = random.Random(seed)
    amp = [rnd.uniform(.35, 1.0) for _ in range(spikes)]
    N, M = spikes * 12, 14
    faces = [(j * N + i, j * N + (i + 1) % N, (j + 1) * N + (i + 1) % N, (j + 1) * N + i) for j in range(2 * M - 1) for i in range(N)]
    o = mesh_obj(ctx, 'брызги', [(math.cos(6.283 * i / N), math.sin(6.283 * i / N), j * .01) for j in range(2 * M) for i in range(N)], faces, mat)

    def upd(t):
        x = (t - at) / life
        o.hide_render = not (0 < x < 1)
        if o.hide_render:
            return
        grow = math.sin(math.pi * clamp(x) ** 0.6)
        rad = r0 + 1.0 * out(x, 2)
        co = []
        for side in (1, -1):
            for j in range(M):
                u = j / (M - 1) if side == 1 else 1 - j / (M - 1)
                for i in range(N):
                    a, k = 2 * math.pi * i / N, i / 12
                    f = k - int(k)
                    e = amp[int(k)] * math.exp(-((f - 0.5) / 0.17) ** 2)       # тонкий язычок
                    top = h * grow * (0.42 + 0.06 * math.sin(a * 3 + 1) + 0.75 * e * min(1.0, x * 3))
                    zz = top * u
                    bead = 0.05 * math.exp(-((u - 0.93) / 0.07) ** 2)          # валик по краю
                    th = (0.16 * (1 - u) ** 3 + 0.022 + bead * (0.6 + 0.9 * e)) * (1 - 0.5 * x)
                    if u > 0.985:
                        th = 0.002
                    rr = rad + (0.75 * u ** 1.6) * grow * (0.7 + 0.35 * e) + side * th
                    co += [rr * math.cos(a), rr * math.sin(a), z + zz]
        o.data.vertices.foreach_set('co', co)
        o.data.update()
    ctx.per_frame.append(upd)
    return o


def drops(ctx, mat, n=40, at=0.0, origin=(0, 0, 0.3), speed=(2.5, 5.0), up=(3.0, 6.5), size=(0.03, 0.1), seed=5, g=9.0):
    """Капли, которые разлетаются от удара."""
    rnd = random.Random(seed)
    base = None
    for i in range(n):
        a, sp, uz, r = rnd.uniform(0, 6.28), rnd.uniform(*speed), rnd.uniform(*up), rnd.uniform(*size) * rnd.uniform(.5, 1)
        o = ball(ctx, 1, mat, 'капля', sub=2) if base is None else copy(ctx, base)
        base = base or o
        d0 = rnd.uniform(0.9, 1.3)

        def f(t, a=a, sp=sp, uz=uz, r=r, d0=d0):
            q = t - at
            if q <= 0:
                return dict(loc=(0, 0, -5), scale=1e-3)
            zz = origin[2] + uz * q - g * q * q / 2
            dd = d0 + sp * q
            k = r if zz > 0 else r * max(0.0, 1 + zz * 2)
            return dict(loc=(origin[0] + dd * math.cos(a), origin[1] + dd * math.sin(a), max(zz, 0.0)), scale=(k, k, k * (1.25 if zz > 0 else .4)))
        ctx.animate(o, f)


def float_around(ctx, obj_factory, n, r=(2.0, 3.4), z=(0.5, 4.5), size=(0.6, 1.1), seed=9, spin=1.2, drift=0.25, y=(-1.0, 2.5)):
    """Предметы парят вокруг героя (цветы, кубики, монеты)."""
    rnd = random.Random(seed)
    base = None
    for i in range(n):
        o = obj_factory() if base is None else copy(ctx, base)
        base = base or o
        side = -1 if i % 2 else 1
        p = (side * rnd.uniform(*r), rnd.uniform(*y), rnd.uniform(*z))
        s, sd = rnd.uniform(*size), rnd.uniform(0, 50)
        r0 = [rnd.uniform(0, 6.28) for _ in range(3)]
        ctx.animate(o, lambda t, p=p, s=s, sd=sd, r0=r0: dict(
            loc=(p[0] + drift * noise(t, sd), p[1], p[2] + drift * noise(t, sd + 7) - 0.25 * t),
            rot=(r0[0] + spin * t * .6, r0[1] + spin * t * .4, r0[2] + spin * t), scale=s))


# ---------- отражения и готовые модели ----------
def studio_env(ctx, fon=(0.004, 0.004, 0.005), sila=1.0, tsvet=(1.0, 0.97, 0.92), polosy=True):
    """Невидимая студия для отражений: камера видит тёмный мир (или ваш фон), а стекло, металл и мокрый пол
    отражают софтбоксы — две вертикальные полосы по бокам и потолочный. Даёт «дорогие» блики почти без лишнего времени.
    Лучше всего для металла, жести, стекла на тёмном полу. Над светлой лужей или озером мёда проверь кадр: может лечь белым прямоугольником."""
    w = ctx.scene.world
    nt = w.node_tree
    n, l = nt.nodes, nt.links
    n.clear()
    out_ = n.new('ShaderNodeOutputWorld')
    tc, sep, lp = n.new('ShaderNodeTexCoord'), n.new('ShaderNodeSeparateXYZ'), n.new('ShaderNodeLightPath')
    l.new(tc.outputs['Generated'], sep.inputs[0])

    def m(op, a, b=None, c_=None):
        q = n.new('ShaderNodeMath')
        q.operation = op
        for k, v in enumerate((a, b, c_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                q.inputs[k].default_value = v
            else:
                l.new(v, q.inputs[k])
        return q.outputs[0]
    x, z = sep.outputs['X'], sep.outputs['Z']
    side = m('GREATER_THAN', m('ABSOLUTE', x), .72) if polosy else m('MULTIPLY', x, 0)
    band = m('MULTIPLY', m('GREATER_THAN', z, .06), m('LESS_THAN', z, .6))   # не ниже горизонта: мокрый пол полосы не ловит
    top = m('GREATER_THAN', z, .86)
    e = m('ADD', m('MULTIPLY', m('MULTIPLY', side, band), 6.0), m('MULTIPLY', top, 3.0))
    e = m('ADD', e, m('MULTIPLY', m('MAXIMUM', z, 0), .25))
    env, dark, mx = n.new('ShaderNodeBackground'), n.new('ShaderNodeBackground'), n.new('ShaderNodeMixShader')
    env.inputs['Color'].default_value = (*tsvet, 1)
    l.new(m('MULTIPLY', e, sila), env.inputs['Strength'])
    dark.inputs['Color'].default_value = (*fon, 1)
    dark.inputs['Strength'].default_value = 1.0
    l.new(lp.outputs['Is Camera Ray'], mx.inputs[0])
    l.new(env.outputs[0], mx.inputs[1])
    l.new(dark.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], out_.inputs['Surface'])
    return w


def skachat(url, papka='~/.zavod-3d/modeli'):
    """Скачать файл один раз (повторно берётся из папки). В облаке Claude домен должен быть в разрешённых, иначе ошибка с подсказкой."""
    papka = os.path.expanduser(papka)
    os.makedirs(papka, exist_ok=True)
    dst = os.path.join(papka, url.split('?')[0].rstrip('/').split('/')[-1])
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'zavod-3d'})
        with urllib.request.urlopen(req, timeout=120) as r, open(dst + '.part', 'wb') as f:
            f.write(r.read())
        os.replace(dst + '.part', dst)
    except Exception as e:
        host = url.split('/')[2]
        raise SystemExit(f'Не скачалось {url}: {e}. В облаке Claude добавь домен {host} в разрешённые (настройки окружения → Network → Allowed domains) или пришли файл модели в чат.')
    return dst


def polyhaven(asset_id, res='1k'):
    """Бесплатная модель с Poly Haven (лицензия CC0, можно в рекламе): дерево, камень, мебель, посуда, еда.
    Отдаёт путь к .gltf. Нужны домены api.polyhaven.com и dl.polyhaven.org."""
    files = json.loads(urllib.request.urlopen(urllib.request.Request(f'https://api.polyhaven.com/files/{asset_id}', headers={'User-Agent': 'zavod-3d'}), timeout=60).read())
    g = files['gltf'][res]['gltf']
    papka = os.path.expanduser(f'~/.zavod-3d/modeli/{asset_id}')
    main = skachat(g['url'], papka)
    for rel, it in g.get('include', {}).items():
        d = os.path.join(papka, os.path.dirname(rel))
        skachat(it['url'], d)
    return main


def model(ctx, path, height=3.0, name='модель', na_pol=True):
    """Готовая 3D-модель из файла (.glb, .gltf, .obj, .fbx, .stl): машина, животное, персонаж, которые кодом не слепить.
    Приводится к высоте height и ставится на пол по центру. Отдаёт группу: двигай её через c.animate."""
    ext = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    if ext in ('.glb', '.gltf'):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == '.obj':
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == '.fbx':
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == '.stl':
        bpy.ops.wm.stl_import(filepath=path)
    else:
        raise SystemExit(f'Формат {ext} не знаю: нужен .glb, .gltf, .obj, .fbx или .stl')
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        for c_ in list(o.users_collection):
            if c_ is not ctx.scene.collection:
                c_.objects.unlink(o)
        if o.name not in ctx.scene.collection.objects:
            ctx.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(v) for o in new if o.type == 'MESH' for v in o.bound_box]
    if not pts:
        raise SystemExit('В файле нет сеток')
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    k = height / max(1e-6, hi.z - lo.z)
    root = bpy.data.objects.new(name, None)
    ctx.scene.collection.objects.link(root)
    for o in new:
        if o.parent is None:
            o.parent = root
    root.scale = (k, k, k)
    root.location = (-(lo.x + hi.x) / 2 * k, -(lo.y + hi.y) / 2 * k, -lo.z * k if na_pol else 0)
    holder = bpy.data.objects.new(name + '-группа', None)
    ctx.scene.collection.objects.link(holder)
    root.parent = holder
    return holder

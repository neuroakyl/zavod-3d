"""Приёмы предметной рекламы: облёт, сборка из деталей, проявление из глины, студийный свет для металла и стекла."""
import math

import bpy
from mathutils import Vector

from scena import box, clamp, ease, lamp, out, svet_mat


def deti(obj):
    return [o for o in [obj, *obj.children_recursive] if o.type == 'MESH']


def gabarit(obj):
    """(низ, верх, центр, половина размера) предмета вместе с деталями, по настоящей форме."""
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(b) for o in deti(obj) for b in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi, (lo + hi) / 2, (hi - lo).length / 2


def oblet(ctx, obj, ot=-35, do=12, sec=None, vysota=.12, blizhe=1.18, lens=62, krupno=1.0, vniz=.16):
    """Камера облетает предмет от угла ot до угла do (градусы, 0 = спереди) и плавно садится на финальный кадр.
    Центр берётся по форме предмета, поэтому он не уезжает и не обрезается. krupno: 1.3 крупнее, .8 общий план.
    vniz: насколько опустить предмет в кадре, чтобы сверху осталось место титрам. sec: когда камера села (по умолчанию к концу сцены)."""
    lo, hi, c, _ = gabarit(obj)
    r = max((hi.z - lo.z) / (36 / lens * .52), math.hypot(hi.x - lo.x, hi.y - lo.y) / (20.25 / lens * .80)) / krupno
    sec = sec or ctx.dur
    vid = r * 36 / lens

    def f(t):
        k = out(t / sec, 2)
        a, d = math.radians(ot + (do - ot) * k), r * (1 + (blizhe - 1) * (1 - k))
        a += .01 * max(0, t - sec)                       # после посадки кадр не замирает
        return ((c.x + d * math.sin(a), c.y - d * math.cos(a), c.z + vysota * d), (c.x, c.y, c.z + vniz * vid))
    ctx.camera(f, lens=lens)
    for o in ctx.scene.objects:                         # фон едет за камерой: пятно света всегда за предметом
        if o.get('zadnik'):
            p0 = o.location.copy() - c

            def g(t, p0=p0, rz=o.rotation_euler.z):
                a = math.radians(ot + (do - ot) * out(t / sec, 2))
                return dict(loc=(c.x + p0.x * math.cos(a) - p0.y * math.sin(a), c.y + p0.x * math.sin(a) + p0.y * math.cos(a), c.z + p0.z), rot=(0, 0, rz + a))
            ctx.animate(o, g)


def sborka(ctx, detali, t0=.2, sec=1.1, volna=.22, razbor=False):
    """Предмет собирается из деталей. detali: [(деталь, (dx, dy, dz)), ...] в порядке прихода: откуда деталь приезжает.
    Каждая подходит, выравнивается, держит зазор и мягко садится; следующая стартует раньше, чем села предыдущая (volna).
    razbor=True: наоборот, разлетается и зависает. Деталь ставь на место до вызова. Главную (корпус) в список не клади: она стоит."""
    for i, (o, ot) in enumerate(detali):
        base, v, s = o.location.copy(), Vector(ot), t0 + i * volna

        def f(t, base=base, v=v, s=s, i=i):
            q = clamp((t - s) / sec)
            k = 1 - (.88 * ease(q / .68) + .12 * ease((q - .74) / .26))     # подошла, пауза с зазором, села
            if razbor:
                k = ease(q)
            vis = .012 * math.sin(t * 1.7 + i) * k                              # висит, дышит
            return dict(loc=base + v * k + Vector((0, 0, vis)), rot=(.10 * k * math.sin(i * 2.1), .10 * k * math.cos(i * 1.3), 0))
        ctx.animate(o, f)


def iz_gliny(ctx, obj, t0=.3, sec=1.3, glina=(.34, .32, .30), kromka=(1, .62, .18)):
    """Предмет сначала серый, как из глины, потом снизу вверх по нему проходит светящаяся линия и он становится настоящим."""
    lo, hi, _, _ = gabarit(obj)
    niz, verh = lo.z - .15, hi.z + .15
    gotovo = {}
    for o in deti(obj):
        for sl in o.material_slots:
            m = sl.material
            if not m:
                continue
            if m.name not in gotovo:
                n = m.copy()
                nt = n.node_tree
                N, L = nt.nodes, nt.links
                vyh = next(x for x in N if x.type == 'OUTPUT_MATERIAL').inputs['Surface']
                byl = vyh.links[0].from_socket
                geo, sep, val = N.new('ShaderNodeNewGeometry'), N.new('ShaderNodeSeparateXYZ'), N.new('ShaderNodeValue')
                L.new(geo.outputs['Position'], sep.inputs[0])
                d = N.new('ShaderNodeMath')                       # насколько линия уже выше этой точки
                d.operation = 'SUBTRACT'
                L.new(val.outputs[0], d.inputs[0])
                L.new(sep.outputs['Z'], d.inputs[1])
                k = N.new('ShaderNodeMapRange')
                k.inputs['From Min'].default_value, k.inputs['From Max'].default_value = -.02, .02
                L.new(d.outputs[0], k.inputs['Value'])
                g = N.new('ShaderNodeBsdfDiffuse')
                g.inputs['Color'].default_value = (*glina, 1)
                m1 = N.new('ShaderNodeMixShader')
                L.new(k.outputs[0], m1.inputs[0])
                L.new(g.outputs[0], m1.inputs[1])
                L.new(byl, m1.inputs[2])
                ab, kr = N.new('ShaderNodeMath'), N.new('ShaderNodeMapRange')
                ab.operation = 'ABSOLUTE'
                L.new(d.outputs[0], ab.inputs[0])
                kr.inputs['From Min'].default_value, kr.inputs['From Max'].default_value = .02, .07
                kr.inputs['To Min'].default_value, kr.inputs['To Max'].default_value = 1, 0
                L.new(ab.outputs[0], kr.inputs['Value'])
                e = N.new('ShaderNodeEmission')
                e.inputs['Color'].default_value, e.inputs['Strength'].default_value = (*kromka, 1), 2.2
                m2 = N.new('ShaderNodeMixShader')
                L.new(kr.outputs[0], m2.inputs[0])
                L.new(m1.outputs[0], m2.inputs[1])
                L.new(e.outputs[0], m2.inputs[2])
                L.new(m2.outputs[0], vyh)
                gotovo[m.name] = n
                ctx.per_frame.append(lambda t, val=val: setattr(val.outputs[0], 'default_value', niz + (verh - niz) * ease((t - t0) / sec)))
            sl.link = 'OBJECT'
            sl.material = gotovo[m.name]


def svet_predmet(ctx, obj, sila=1.0, teplo=(1, .90, .76), holod=(.80, .90, 1)):
    """Свет для металла и стекла: блик рисуют две большие светлые панели сбоку-сзади, а чёрные карточки между ними дают чёткий край.
    Ключ слева сзади, поэтому видна и светлая сторона, и тень. Размеры подбираются по предмету."""
    lo, hi, c, r = gabarit(obj)
    z = c.z
    lamp(ctx, (c.x - r * 2.3, c.y + r * .5, z + r * 1.0), c, (r * .7, r * 3.0), 95 * sila * r * r, teplo)
    lamp(ctx, (c.x + r * 2.3, c.y + r * .7, z + r * .5), c, (r * .35, r * 3.0), 62 * sila * r * r, holod)
    lamp(ctx, (c.x - r * 1.2, c.y - r * 2.6, z + r * 1.8), c, (r * 1.8, r * 1.4), 42 * sila * r * r, teplo)
    lamp(ctx, (c.x, c.y + r * .8, z + r * 2.8), c, (r * 2.2, r * .7), 48 * sila * r * r)
    for sx in (-1, 1):
        k = box(ctx, (.03, r * .8, r * 2.6), svet_mat((0, 0, 0), 0), .005, 'чёрная карточка')
        k.location = (c.x + sx * r * 1.9, c.y - r * .9, z)
        k.visible_camera = k.visible_shadow = k.visible_diffuse = False

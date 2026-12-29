"""Кирпичики для уроков и объяснений: природа (гора, лава, море, облако, дождь, дым, искры), стрелки, разрез земли.
Подключай рядом со scena: from urok import *. Подписи к предметам: c.metka(...), см. spravka.md."""
import math
import os
import random

import bpy
import numpy as np
from mathutils import Vector
from mathutils import noise as mn

from scena import FPS, _mat, clamp, copy, ease, group, lathe, mesh_obj, out, solid, tube

ZHAR = ((0.0, (.05, .002, .0005), .5), (.45, (.62, .018, .0), 1.0), (.72, (1.0, .13, .0), 1.0), (1.0, (1.0, .50, .015), 1.0))   # место, цвет: корка, тёмный жар, оранжевый, жёлтый


# ---------- материалы ----------
def svet(color, k=1.0):
    """Ровно светящийся цвет. Лампы его не выбеливают: для солнца, искр, стрелок. У solid(emit=) красный от ламп уходит в розовый."""
    m, nt, b = _mat('светится')
    b.inputs['Base Color'].default_value = (0, 0, 0, 1)
    b.inputs['Specular IOR Level'].default_value = 0
    b.inputs['Emission Color'].default_value = (*color, 1)
    b.inputs['Emission Strength'].default_value = k
    return m


def _n(nt, kind, **inp):
    x = nt.nodes.new('ShaderNode' + kind)
    for k, v in inp.items():
        x.inputs[k.replace('_', ' ')].default_value = v
    return x


def _math(nt, op, a, b=None, c=None, zazhat=False):
    x = nt.nodes.new('ShaderNodeMath')
    x.operation, x.use_clamp = op, zazhat
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            x.inputs[i].default_value = v
        else:
            nt.links.new(v, x.inputs[i])
    return x.outputs[0]


def _zhar(ctx, nt, scale=2.2, skorost=.35, ostyl=None):
    """Жар лавы: корка, трещины, жёлтые прожилки, медленно течёт. Возвращает (цвет, сила) для Emission. ostyl: 0..1 темнее."""
    tc, mp = _n(nt, 'TexCoord'), _n(nt, 'Mapping')
    nt.links.new(tc.outputs['Object'], mp.inputs[0])
    nz = _n(nt, 'TexNoise', Scale=scale, Detail=6.0, Roughness=.62, Distortion=.9)
    nt.links.new(mp.outputs[0], nz.inputs['Vector'])
    f = _math(nt, 'MULTIPLY_ADD', nz.outputs[0], 2.5, -.72, zazhat=True)
    if ostyl is not None:
        f = _math(nt, 'SUBTRACT', f, ostyl, zazhat=True)
    cr = _n(nt, 'ValToRGB')
    el = cr.color_ramp.elements
    el[0].position, el[0].color = ZHAR[0][0], (*ZHAR[0][1], 1)
    el[1].position, el[1].color = ZHAR[3][0], (*ZHAR[3][1], 1)
    for p, col, _ in ZHAR[1:3]:
        e = el.new(p)
        e.color = (*col, 1)
    nt.links.new(f, cr.inputs[0])
    sila = _math(nt, 'MULTIPLY_ADD', f, .35, .72)
    ctx.per_frame.append(lambda t: setattr(mp.inputs['Location'], 'default_value', (.05 * t, 0, skorost * t)))
    return cr.outputs[0], sila


def lava(ctx, scale=2.2, skorost=.35):
    """Материал расплавленной лавы или магмы: тёмная корка и раскалённые прожилки, течёт сам."""
    m, nt, b = _mat('лава')
    col, sila = _zhar(ctx, nt, scale, skorost)
    b.inputs['Base Color'].default_value = (.02, .006, .004, 1)
    b.inputs['Roughness'].default_value = .7
    nt.links.new(col, b.inputs['Emission Color'])
    nt.links.new(sila, b.inputs['Emission Strength'])
    return m


def _skala(nt, b, low, high, z0, z1, melko=7.0, sila=.55):
    """Порода: цвет по высоте, пятна, трещины рельефом."""
    geo, sep = _n(nt, 'NewGeometry'), _n(nt, 'SeparateXYZ')
    nt.links.new(geo.outputs['Position'], sep.inputs[0])
    nz = _n(nt, 'TexNoise', Scale=1.4, Detail=8.0, Roughness=.65)
    nt.links.new(geo.outputs['Position'], nz.inputs['Vector'])
    h = _math(nt, 'DIVIDE', _math(nt, 'SUBTRACT', sep.outputs['Z'], z0), max(1e-3, z1 - z0))
    k = _math(nt, 'ADD', h, _math(nt, 'MULTIPLY_ADD', nz.outputs[0], 1.5, -.75), zazhat=True)
    mx = _n(nt, 'MixRGB')
    mx.inputs[1].default_value, mx.inputs[2].default_value = (*low, 1), (*high, 1)
    nt.links.new(k, mx.inputs[0])
    n2 = _n(nt, 'TexNoise', Scale=melko, Detail=9.0, Roughness=.7)
    nt.links.new(geo.outputs['Position'], n2.inputs['Vector'])
    bp = _n(nt, 'Bump', Strength=sila, Distance=.12)
    nt.links.new(n2.outputs[0], bp.inputs['Height'])
    dark = _n(nt, 'MixRGB', Fac=.75)
    dark.blend_type = 'MULTIPLY'
    nt.links.new(mx.outputs[0], dark.inputs[1])
    c2 = _n(nt, 'ValToRGB')
    c2.color_ramp.elements[0].position, c2.color_ramp.elements[0].color = .3, (.32, .3, .3, 1)
    c2.color_ramp.elements[1].position, c2.color_ramp.elements[1].color = .68, (1.25, 1.2, 1.15, 1)
    nt.links.new(n2.outputs[0], c2.inputs[0])
    nt.links.new(c2.outputs[0], dark.inputs[2])
    nt.links.new(dark.outputs[0], b.inputs['Base Color'])
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = .88


# ---------- рельеф ----------
VULKAN = ((0.0, 3.55), (.42, 3.62), (.62, 3.95), (.85, 3.72), (1.4, 2.85), (2.2, 1.85), (3.3, 1.0), (4.8, .4), (7.0, .06), (12.0, 0.0))


def _prof(prof, r):
    return np.interp(r, [p[0] for p in prof], [p[1] for p in prof])


def gora(ctx, prof=VULKAN, low=(.13, .085, .055), high=(.055, .042, .04), lava_ot=None, lava_za=2.2, potoki=(-1.75, -1.25, -2.2, -.7), shirina=.17,
         razmer=11.0, n=300, gryad=.5, seed=4):
    """Гора или вулкан с настоящими гребнями и промоинами. prof: (расстояние от вершины, высота); VULKAN с кратером, без кратера начни с вершины.
    lava_ot: секунда, с которой лава потечёт по склону (None: без лавы), lava_za: за сколько дойдёт донизу. Лава нарисована в самом склоне:
    не висит в воздухе и не пересекается. potoki: стороны потоков в радианах, -1.57 прямо на камеру. Отдаёт объект; высота склона: gora_z."""
    xs = np.linspace(-razmer, razmer, n)
    ys = np.linspace(-razmer * .62, razmer * .62, int(n * .62))
    X, Y = np.meshgrid(xs, ys)
    R, A = np.hypot(X, Y), np.arctan2(Y, X)
    Z = _prof(prof, R)
    top = max(p[1] for p in prof)
    amp = np.clip((R - .5) / 1.6, 0, 1) * np.clip(Z / top * 2.2, .10, 1)
    D = np.empty_like(Z)
    for j in range(Z.shape[0]):
        for i in range(Z.shape[1]):
            a, r = A[j, i], R[j, i]
            greb = mn.ridged_multi_fractal(Vector((math.cos(a) * 2.6 + seed, math.sin(a) * 2.6, r * .16)), 1.0, 2.1, 4, 1.0, 2.0) - 1.05
            melk = mn.fractal(Vector((X[j, i] * 1.1, Y[j, i] * 1.1, seed)), 1.0, 2.0, 4)
            D[j, i] = greb * .62 + melk * .42
    Z = Z + D * gryad * amp
    potok = np.zeros_like(Z)          # 0: камень, 1: середина потока
    kogda = np.zeros_like(Z)          # 0: у кратера, 1: внизу
    if lava_ot is not None:
        rk = max((p for p in prof), key=lambda p: p[1])[0]
        gy, gx = np.gradient(Z, ys, xs)
        for q, a0 in enumerate(potoki):
            p = np.array([math.cos(a0), math.sin(a0)]) * rk
            d = np.array([math.cos(a0), math.sin(a0)])
            put, L = [], 0.0
            for _ in range(260):      # поток сам ищет дорогу вниз по промоинам
                i, j = int(round((p[0] - xs[0]) / (xs[1] - xs[0]))), int(round((p[1] - ys[0]) / (ys[1] - ys[0])))
                if not (1 < i < n - 2 and 1 < j < len(ys) - 2):
                    break
                put.append((p[0], p[1], L))
                g = -np.array([gx[j, i], gy[j, i]])
                g = g / (np.linalg.norm(g) + 1e-6)
                rad = p / (np.linalg.norm(p) + 1e-6)
                d = d * .74 + g * .20 + rad * .10 + .05 * math.sin(L * 4.5 + q * 1.9) * np.array([-rad[1], rad[0]])
                d /= np.linalg.norm(d)
                p = p + d * .03
                L += .03
            dl = 3.2 + .9 * ((q * 37) % 10) / 10 - .55 * (q % 2)
            for x, y, l in put[::2]:
                if l > dl:
                    break
                w = shirina * (1.0, .62, .8, .5)[q % 4] * (.62 + .6 * l / dl) * (1 + .35 * math.sin(l * 5 + q * 2))
                k = np.clip(1.35 - np.hypot(X - x, Y - y) / w, 0, 1)
                luch = k > potok
                kogda[luch] = l / dl
                potok = np.maximum(potok, k)
        krat = np.clip((rk - R) / .12, 0, 1)
        kogda[krat > potok] = 0
        potok = np.maximum(potok, krat)
        Z = Z + np.where(R > rk, potok * .035, 0)
    ny, nx = Z.shape
    verts = np.stack([X, Y, Z], -1).reshape(-1, 3)
    idx = np.arange(nx * ny).reshape(ny, nx)
    faces = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    m, nt, b = _mat('склон')
    _skala(nt, b, low, high, top * .1, top * .8)
    o = mesh_obj(ctx, 'гора', verts.tolist(), faces.tolist(), m)
    if lava_ot is not None:
        for nm, arr in (('potok', potok), ('kogda', kogda)):
            at = o.data.attributes.new(nm, 'FLOAT', 'POINT')
            at.data.foreach_set('value', arr.reshape(-1).astype(np.float32))
        ap, ak, now = _n(nt, 'Attribute'), _n(nt, 'Attribute'), _n(nt, 'Value')
        ap.attribute_name, ak.attribute_name = 'potok', 'kogda'
        ctx.per_frame.append(lambda t: setattr(now.outputs[0], 'default_value', out((t - lava_ot) / lava_za, 1.6) * 1.1 - .02))
        nz = _n(nt, 'TexNoise', Scale=6.0, Detail=5.0)
        rvan = _math(nt, 'ADD', ap.outputs['Fac'], _math(nt, 'MULTIPLY_ADD', nz.outputs[0], .8, -.4))
        krai = _math(nt, 'MULTIPLY', _math(nt, 'SUBTRACT', rvan, .34), 5.0, zazhat=True)
        front = _math(nt, 'MULTIPLY', _math(nt, 'SUBTRACT', now.outputs[0], ak.outputs['Fac']), 14.0, zazhat=True)
        mask = _math(nt, 'MULTIPLY', krai, front)
        col, sila = _zhar(ctx, nt, 3.2, .5, _math(nt, 'MULTIPLY', ak.outputs['Fac'], .22))
        nt.links.new(col, b.inputs['Emission Color'])
        nt.links.new(_math(nt, 'MULTIPLY', sila, mask), b.inputs['Emission Strength'])
    o['zs'] = 0
    ctx.gora_z = lambda x, y: float(Z[min(ny - 1, max(0, int(round((y - ys[0]) / (ys[1] - ys[0]))))), min(nx - 1, max(0, int(round((x - xs[0]) / (xs[1] - xs[0])))))])
    return o


def razrez(ctx, prof=VULKAN, glub=6.5, kamera=(0, -2.5, 2.0, .95), zherlo=.26, podyom=None, low=(.15, .095, .06), high=(.06, .046, .043), shir=6.2, n=230, seed=4):
    """Земля в разрезе: стенка со слоями, внутри камера магмы (x, z, полуширина, полувысота) и жерло до кратера.
    podyom(t) -> 0..1: докуда магма поднялась по жерлу. Срез стоит на y=0, за ним половина горы. Камеру веди чуть сбоку: видно объём."""
    top = max(p[1] for p in prof)
    xs = np.linspace(-shir, shir, n)
    kx, kz, kw, kh = kamera
    verts, mg, vys = [], [], []
    rows = int(n * 1.0)
    zt = np.array([_prof(prof, abs(x)) + .10 * mn.fractal(Vector((x * 1.5, 0, seed)), 1.0, 2.0, 4) * min(1, abs(x)) for x in xs])
    for j in range(rows):
        v = j / (rows - 1)
        for i, x in enumerate(xs):
            z = -glub + (zt[i] + glub) * v
            wob = .16 * mn.noise(Vector((x * .9, z * .9, 3.1))) + .05 * mn.noise(Vector((x * 3, z * 3, 7)))
            dk = 1 - math.hypot((x - kx) / kw, (z - kz) / kh) + wob * .8
            w = zherlo * (1 + .5 * mn.noise(Vector((0, z * 1.3, 1)))) + .45 * math.exp(-max(0, z - kz - kh * .8) * 3)
            dz = (w - abs(x - kx * (1 - clamp((z - kz) / 2)) - .10 * mn.noise(Vector((5, z * .8, 0))))) / .5 if z > kz else -1
            d = max(dk, dz)
            mg.append(d)
            vys.append(clamp((z - kz) / (top - kz)))
            verts.append((x, .5 * ease(clamp(d / .22)) - .05 * mn.fractal(Vector((x * 2, z * 2, 1)), 1.0, 2.0, 3), z))
    faces = [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i) for j in range(rows - 1) for i in range(n - 1)]
    m, nt, b = _mat('разрез')
    geo, sep = _n(nt, 'NewGeometry'), _n(nt, 'SeparateXYZ')
    nt.links.new(geo.outputs['Position'], sep.inputs[0])
    nz = _n(nt, 'TexNoise', Scale=.55, Detail=4.0)
    nt.links.new(geo.outputs['Position'], nz.inputs['Vector'])
    zz = _math(nt, 'ADD', sep.outputs['Z'], _math(nt, 'MULTIPLY_ADD', nz.outputs[0], 1.6, -.8))
    cr = _n(nt, 'ValToRGB')
    cr.color_ramp.interpolation = 'CONSTANT'
    el = cr.color_ramp.elements
    sloi = [(0, (.045, .030, .034)), (.16, (.085, .046, .038)), (.30, (.14, .070, .042)), (.42, (.10, .058, .046)), (.52, (.21, .115, .055)), (.60, low), (.80, high)]
    el[0].position, el[0].color = 0, (*sloi[0][1], 1)
    el[1].position, el[1].color = sloi[-1][0], (*sloi[-1][1], 1)
    for p, col in sloi[1:-1]:
        e = el.new(p)
        e.color = (*col, 1)
    nt.links.new(_math(nt, 'DIVIDE', _math(nt, 'ADD', zz, glub), glub + top), cr.inputs[0])
    n2 = _n(nt, 'TexNoise', Scale=5.0, Detail=9.0, Roughness=.7)
    nt.links.new(geo.outputs['Position'], n2.inputs['Vector'])
    dark = _n(nt, 'MixRGB', Fac=.6)
    dark.blend_type = 'MULTIPLY'
    nt.links.new(cr.outputs[0], dark.inputs[1])
    c2 = _n(nt, 'ValToRGB')
    c2.color_ramp.elements[0].position, c2.color_ramp.elements[0].color = .3, (.35, .33, .33, 1)
    c2.color_ramp.elements[1].position, c2.color_ramp.elements[1].color = .7, (1.3, 1.25, 1.2, 1)
    nt.links.new(n2.outputs[0], c2.inputs[0])
    nt.links.new(c2.outputs[0], dark.inputs[2])
    nt.links.new(dark.outputs[0], b.inputs['Base Color'])
    bp = _n(nt, 'Bump', Strength=.6, Distance=.12)
    nt.links.new(n2.outputs[0], bp.inputs['Height'])
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = .9
    o = mesh_obj(ctx, 'разрез', verts, faces, m)
    for nm, arr in (('magma', mg), ('vys', vys)):
        o.data.attributes.new(nm, 'FLOAT', 'POINT').data.foreach_set('value', np.array(arr, np.float32))
    am, av, now = _n(nt, 'Attribute'), _n(nt, 'Attribute'), _n(nt, 'Value')
    am.attribute_name, av.attribute_name = 'magma', 'vys'
    now.outputs[0].default_value = 1.2
    f = podyom or (lambda t: .35)
    ctx.per_frame.append(lambda t: setattr(now.outputs[0], 'default_value', mix_(.22, 1.05, f(t))))
    mask = _math(nt, 'MULTIPLY', _math(nt, 'MULTIPLY', _math(nt, 'SUBTRACT', am.outputs['Fac'], .10), 9.0, zazhat=True),
                 _math(nt, 'MULTIPLY', _math(nt, 'SUBTRACT', now.outputs[0], av.outputs['Fac']), 40.0, zazhat=True))
    col, sila = _zhar(ctx, nt, 1.5, .4)
    nt.links.new(col, b.inputs['Emission Color'])
    nt.links.new(_math(nt, 'MULTIPLY', sila, mask), b.inputs['Emission Strength'])
    # пустое жерло темнее породы
    dk = _n(nt, 'MixRGB')
    dk.inputs[2].default_value = (.008, .006, .007, 1)
    nt.links.new(_math(nt, 'MULTIPLY', _math(nt, 'SUBTRACT', am.outputs['Fac'], .06), 8.0, zazhat=True), dk.inputs[0])
    nt.links.new(dark.outputs[0], dk.inputs[1])
    nt.links.new(dk.outputs[0], b.inputs['Base Color'])
    # задняя половина горы: срез не висит плоской картинкой
    g = gora(ctx, prof, low, high, seed=seed, razmer=shir * 1.7, n=200)
    g.location = (0, .02, -.03)
    me = g.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    co[1::3] = np.maximum(co[1::3], .55)
    me.vertices.foreach_set('co', co)
    return o


def mix_(a, b, k):
    return a + (b - a) * k


# ---------- дым, облака, пар ----------
def _klub(path, seed, n=256):
    """Клуб дыма: мягкий комок с объёмом. R: свет, A: прозрачность."""
    rnd = np.random.default_rng(seed)
    y, x = np.mgrid[-1:1:n * 1j, -1:1:n * 1j]
    h = np.zeros((n, n))
    for i in range(90):
        r = rnd.uniform(.10, .34)
        d, a = (1 - r) * .74 * rnd.uniform(0, 1) ** .6, rnd.uniform(0, 6.283)
        q = r * r - (x - d * math.cos(a)) ** 2 - (y - d * math.sin(a)) ** 2
        h = np.maximum(h, np.sqrt(np.clip(q, 0, None)) + .35 * (1 - d))
    from PIL import Image
    def razm(q):
        k = np.exp(-np.arange(-3 * q, 3 * q + 1) ** 2 / (2 * q * q))
        k /= k.sum()
        a = np.apply_along_axis(lambda v: np.convolve(v, k, 'same'), 0, h)
        return np.apply_along_axis(lambda v: np.convolve(v, k, 'same'), 1, a)
    h = h * .18 + razm(4) * .42 + razm(14) * .40
    gy, gx = np.gradient(h, 2 / n)
    k = 1 / np.sqrt(gx ** 2 + gy ** 2 + 1)
    light = np.clip((gx * .45 + gy * .75 + .75) * k, 0, 1.3) / 1.3
    r = np.hypot(x, y)
    al = np.clip((h - .06) / .42, 0, 1) * np.clip((1 - r) / .30, 0, 1)
    al = al * al * (3 - 2 * al)
    Image.fromarray((np.dstack([light, light, light, al]) * 255).astype(np.uint8), 'RGBA').save(path)
    return path


def klub_mat(svetlyi, tyomnyi, plotnost=.9, k=1.0, seed=1, snizu=None):
    """Материал клуба: светлая сторона, тень, прозрачные края. snizu: цвет подсветки снизу (отблеск лавы)."""
    d = os.path.join(os.path.expanduser('~/.zavod-3d'), 'klub')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f'klub3-{seed}.png')
    if not os.path.exists(p):
        _klub(p, seed)
    m = bpy.data.materials.new('клуб')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tx, mx, em, tr, ms, o_, oi = (nt.nodes.new('ShaderNode' + x) for x in ('TexImage', 'MixRGB', 'Emission', 'BsdfTransparent', 'MixShader', 'OutputMaterial', 'ObjectInfo'))
    tx.image = bpy.data.images.load(p, check_existing=True)
    tx.image.colorspace_settings.name = 'Non-Color'
    mx.inputs[1].default_value, mx.inputs[2].default_value = (*tyomnyi, 1), (*svetlyi, 1)
    nt.links.new(tx.outputs[0], mx.inputs[0])
    col = mx.outputs[0]
    if snizu:
        geo, sep, m2 = _n(nt, 'NewGeometry'), _n(nt, 'SeparateXYZ'), _n(nt, 'MixRGB')
        m2.blend_type = 'ADD'
        m2.inputs[2].default_value = (*snizu[0], 1)
        nt.links.new(geo.outputs['Position'], sep.inputs[0])
        nt.links.new(_math(nt, 'DIVIDE', _math(nt, 'SUBTRACT', snizu[2], sep.outputs['Z']), snizu[2] - snizu[1], zazhat=True), m2.inputs[0])
        nt.links.new(col, m2.inputs[1])
        col = m2.outputs[0]
    nt.links.new(col, em.inputs[0])
    em.inputs[1].default_value = k
    # прозрачность каждого клуба: через цвет объекта (альфа), её двигает dym
    nt.links.new(_math(nt, 'MULTIPLY', _math(nt, 'MULTIPLY', tx.outputs['Alpha'], oi.outputs['Alpha']), plotnost), ms.inputs[0])
    nt.links.new(tr.outputs[0], ms.inputs[1])
    nt.links.new(em.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], o_.inputs[0])
    return m


def dym(ctx, origin, svetlyi=(.24, .20, .20), tyomnyi=(.022, .017, .02), vysota=3.0, shirina=1.5, n=46, srok=3.2, r=(.35, 1.0), plotnost=.92, veter=.25, seed=3, snizu=None):
    """Столб дыма, пепла или пара из точки origin: клубы растут, поднимаются и тают. Пар: svetlyi=(1,1,1), tyomnyi=(.6,.7,.85), plotnost=.35, n=24.
    snizu=((.9,.2,.02), z низа, z верха): отблеск лавы на нижних клубах."""
    ctx.scene.cycles.transparent_max_bounces = 48
    rnd = random.Random(seed)
    mats = [klub_mat(svetlyi, tyomnyi, plotnost, seed=s, snizu=snizu) for s in (1, 2, 3, 4)]
    cam = ctx.cam
    for i in range(n):
        o = mesh_obj(ctx, 'клуб', [(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1)], [(0, 1, 2, 3)], mats[i % 4], smooth=False, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
        o.visible_shadow = o.visible_glossy = o.visible_diffuse = False
        ph, a, d, kr, vr = i / n, rnd.uniform(0, 6.283), rnd.uniform(.25, 1), rnd.uniform(0, 6.283), rnd.uniform(-.5, .5)
        k = rnd.uniform(.8, 1.2)
        fl = -1 if rnd.random() < .5 else 1

        def f(t, ph=ph, a=a, d=d, kr=kr, vr=vr, k=k, fl=fl, o=o):
            u = (t / srok + ph) % 1.0
            sp = u ** .8
            x = origin[0] + shirina * d * math.cos(a) * sp ** 1.3 + veter * u * u * 2
            y = origin[1] + shirina * .5 * d * math.sin(a) * sp ** 1.3
            s = (r[0] + (r[1] - r[0]) * sp) * k
            o.color = (1, 1, 1, clamp(u * 9) * clamp((1 - u) * 3.2))
            z = origin[2] + vysota * u ** .85
            p = Vector((x, y, z))
            q = (cam.location - p).to_track_quat('-Y', 'Z').to_euler()
            o.rotation_mode = 'XYZ'
            o.location, o.rotation_euler, o.scale = p, (q[0], kr * .25 + vr * u, q[2]), (s * fl, s, s)
        ctx.per_frame.append(f)


def par(ctx, origin, vysota=1.9, plotnost=.20, seed=3):
    """Пар над горячим (кофе, плов, суп): тонкий, белый, тает. На тёмном или цветном фоне, на белом не виден."""
    for i, x in enumerate((-.28, .26)):
        dym(ctx, (origin[0] + x, origin[1], origin[2]), svetlyi=(1, 1, 1), tyomnyi=(.75, .8, .9), plotnost=plotnost, n=16, vysota=vysota * (1 - .15 * i), shirina=.22, r=(.10, .42), veter=.12, seed=seed + i)


def pshik(ctx, otkuda, kuda=(1, 0, .12), at=.4, dlina=2.6, color=(1, .97, .94), n=26, kapli=140, seed=5):
    """Распыление (духи, спрей): мягкое облачко тумана и мелкая пыль капель из точки otkuda в сторону kuda с секунды at. Расходится и тает."""
    ctx.scene.cycles.transparent_max_bounces = 48
    from scena import ball
    rnd = random.Random(seed)
    v0 = Vector(kuda).normalized()
    bok, vv = v0.cross(Vector((0, 1, 0))).normalized(), Vector((0, 1, 0))
    mats = [klub_mat(color, tuple(c * .82 for c in color), .11, seed=s) for s in (1, 2, 3, 4)]
    for i in range(n):
        o = mesh_obj(ctx, 'туман', [(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1)], [(0, 1, 2, 3)], mats[i % 4], smooth=False, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
        o.visible_shadow = o.visible_diffuse = False
        s0, a, b, kr, dl = rnd.uniform(0, .55), rnd.gauss(0, .20), rnd.gauss(0, .20), rnd.uniform(0, 6.28), rnd.uniform(.35, 1.05)

        def f(t, o=o, s0=s0, a=a, b=b, kr=kr, dl=dl):
            q = t - at - s0
            o.hide_render = q <= 0
            if q <= 0:
                return
            u = dlina * dl * (1 - math.exp(-q * 2.6))
            p = Vector(otkuda) + v0 * u + bok * a * u + vv * b * u + Vector((0, 0, .06 * q))
            s = .06 + .30 * u
            o.color = (1, 1, 1, clamp(q * 14) * clamp(1.25 - q * .55))
            r = (ctx.cam.location - p).to_track_quat('-Y', 'Z').to_euler()
            o.location, o.rotation_euler, o.scale = p, (r[0], kr, r[2]), (s, s, s)
        ctx.per_frame.append(f)
    base = ball(ctx, 1, svet(color, .9), 'пыль', sub=1)
    for i in range(kapli):
        o = base if i == 0 else copy(ctx, base)
        s0, a, b, dl, r = rnd.uniform(0, .6), rnd.gauss(0, .17), rnd.gauss(0, .17), rnd.uniform(.3, 1.2), rnd.uniform(.006, .015)

        def g(t, s0=s0, a=a, b=b, dl=dl, r=r):
            q = t - at - s0
            if q <= 0:
                return dict(loc=otkuda, scale=1e-4)
            u = dlina * dl * (1 - math.exp(-q * 3.2))
            p = Vector(otkuda) + v0 * u + bok * a * u + vv * b * u - Vector((0, 0, .22 * q * q))
            return dict(loc=p, scale=r * clamp(1.5 - q))
        ctx.animate(o, g)


def oblako(ctx, color=(.93, .95, 1.0), emit=.12, seed=1, n=9, shir=1.6):
    """Пухлое облако снизу плоское, ширина около 4. Тучу делай color=(.2,.26,.4), emit=.04. Двигай через c.animate."""
    import bmesh
    from mathutils import Matrix
    rnd = random.Random(seed)
    bm = bmesh.new()
    for i in range(n):
        u = -1 + 2 * i / (n - 1)
        r = (.42 + .46 * (1 - u * u)) * rnd.uniform(.85, 1.15)
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r, matrix=Matrix.Translation(Vector((u * shir, rnd.uniform(-.25, .25), .42 * (1 - u * u) * rnd.uniform(.5, 1.2)))))
    for v in bm.verts:
        v.co.z = max(v.co.z, -.4)
    me = bpy.data.meshes.new('облако')
    bm.to_mesh(me)
    bm.free()
    me.materials.append(solid(color, .95, emit=emit))
    o = ctx.add(bpy.data.objects.new('облако', me))
    md = o.modifiers.new('слить', 'REMESH')
    md.mode, md.voxel_size, md.use_smooth_shade = 'VOXEL', .07, True
    sm = o.modifiers.new('мягче', 'SMOOTH')
    sm.factor, sm.iterations = .5, 6
    return o


# ---------- вода и огонь ----------
def more(ctx, color=(.004, .14, .30), volna=.13, z=0.0, n=150):
    """Море до горизонта: живые волны. Горизонт окажется чуть ниже середины кадра, если камера на высоте 3-4."""
    xs, ys = np.linspace(-13, 13, n), np.linspace(-9, 8.9, n)
    X, Y = np.meshgrid(xs, ys)

    def zed(t):
        q = .6 * np.sin(X * 1.3 + Y * 2.3 + t * 2.4) + .25 * np.sin(-X * 2.7 + Y * 1.4 + t * 3.1) + .3 * np.sin(Y * 4.2 + t * 2 + X * .6) + .12 * np.sin(X * 6.1 + Y * 5.3 - t * 3.7)
        return z + volna * q
    idx = np.arange(n * n).reshape(n, n)
    faces = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    o = mesh_obj(ctx, 'море', np.stack([X, Y, zed(0)], -1).reshape(-1, 3).tolist(), faces.tolist(), solid(color, .14, 0, .5, bump=.12, bump_scale=9))

    def upd(t):
        o.data.vertices.foreach_set('co', np.stack([X, Y, zed(t)], -1).reshape(-1))
        o.data.update()
    ctx.per_frame.append(upd)
    return o


def dozhd(ctx, verh=2.8, niz=0.05, shir=1.8, n=130, color=(.55, .80, 1.0), seed=8, krugi=True):
    """Дождь из тучи: тонкие быстрые капли и круги на воде. verh: высота низа тучи."""
    rnd = random.Random(seed)
    from scena import ball
    m = svet(color, .9)
    base = ball(ctx, 1.0, m, 'капля', sub=2)
    for i in range(n):
        d = base if i == 0 else copy(ctx, base)
        x, y, ph, sp, k = rnd.uniform(-shir, shir), rnd.uniform(-.9, .9), rnd.random(), rnd.uniform(.9, 1.15), rnd.uniform(.6, 1.1)

        def f(t, x=x, y=y, ph=ph, sp=sp, k=k):
            u = (t * 1.9 * sp + ph) % 1.0
            return dict(loc=(x - .12 * u, y, verh - (verh - niz) * u), scale=(.013 * k, .013 * k, .17 * k), rot=(0, .04, 0))
        ctx.animate(d, f)
    if krugi:
        ring = solid((.6, .8, .95), .15, coat=.5)
        for i in range(18):
            o = lathe(ctx, 'круг', [(1.0, 0), (.965, .03), (.93, 0)], ring, 40)
            x, y, ph = rnd.uniform(-shir, shir), rnd.uniform(-1.8, 1.0), rnd.random()

            def g(t, x=x, y=y, ph=ph):
                u = (t * 1.3 + ph) % 1.0
                k = .04 + .30 * u
                return dict(loc=(x, y, niz + .06), scale=(k, k, max(1e-3, .5 * (1 - u))))
            ctx.animate(o, g)


def iskry(ctx, origin, n=220, vverh=(3.0, 6.2), storona=1.7, g=6.5, size=(.007, .017), seed=3, at=0.0):
    """Непрерывный фонтан раскалённых искр: каждая вытянута по полёту. origin: откуда бьёт, at: с какой секунды."""
    from scena import ball
    rnd = random.Random(seed)
    mats = [svet((1, .10, .0), 1.0), svet((1, .26, .0), 1.15), svet((1, .52, .03), 1.35)]
    base = [ball(ctx, 1, m, 'искра', sub=2) for m in mats]
    for i in range(n):
        o = base[i] if i < 3 else copy(ctx, base[i % 3])
        a, q0 = rnd.uniform(0, 6.283), rnd.random() ** .7
        vx, vy, vz = storona * q0 * math.cos(a), storona * .6 * q0 * math.sin(a), rnd.uniform(*vverh)
        r, per = rnd.uniform(*size), 2 * vz / g
        ph = rnd.uniform(0, per)

        def f(t, vx=vx, vy=vy, vz=vz, r=r, per=per, ph=ph):
            if t < at:
                return dict(loc=origin, scale=1e-3)
            q = (t - at + ph) % per if t - at + ph > per or at == 0 else max(0.0, t - at + ph - per * .0) % per
            v = Vector((vx, vy, vz - g * q))
            p = (origin[0] + vx * q, origin[1] + vy * q, origin[2] + vz * q - g * q * q / 2)
            k = clamp(q * 14) * clamp((per - q) * 5)
            dl = 2 + 2.6 * v.length
            return dict(loc=p, rot=v.to_track_quat('Z', 'Y').to_euler(), scale=(r * k, r * k, r * k * dl))
        ctx.animate(o, f)


def solnce(ctx, pos, r=.6, luchi=12):
    """Солнце с лучами, лучи медленно крутятся. Не пачкает воду рыжими пятнами."""
    from scena import ball
    m = svet((1.0, .50, .02), 1.6)
    parts = [ball(ctx, r, m, 'солнце', sub=5)]
    for k in range(luchi):
        a = 2 * math.pi * k / luchi
        d0, d1 = r * 1.32, r * (1.95 if k % 2 else 1.72)
        parts.append(tube(ctx, [(d0 * math.cos(a), 0, d0 * math.sin(a)), (d1 * math.cos(a), 0, d1 * math.sin(a))], [.06 * r / .6, .03 * r / .6], m, 10, 'луч'))
    for o in parts:
        o.visible_glossy = False
    g = group(ctx, parts, name='солнце')
    ctx.animate(g, lambda t: dict(loc=pos, rot=(0, .3 * t, 0), scale=1 + .03 * math.sin(t * 4)))
    return g


def strelka(ctx, puti, color=(1, 1, 1), tolsh=.07, t0=0.0, dur=.6, k=1.6):
    """Объёмная стрелка вдоль точек puti [(x,y,z), ...]: вырастает с секунды t0 за dur, потом стоит. Две точки: прямая, три и больше: плавная дуга."""
    pts = [Vector(p) for p in puti]
    if len(pts) > 2:
        gl = []
        for i in range(len(pts) - 1):
            p0, p1, p2, p3 = pts[max(0, i - 1)], pts[i], pts[i + 1], pts[min(len(pts) - 1, i + 2)]
            for s in range(10):
                t = s / 10
                gl.append(.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
        pts = gl + [pts[-1]]
    dl = [0.0]
    for a, b in zip(pts, pts[1:]):
        dl.append(dl[-1] + (b - a).length)
    L, N, S = dl[-1], 40, 14
    hl, hr = min(tolsh * 5, L * .4), tolsh * 2.6

    def na(s):
        s = clamp(s, 0, L)
        for i in range(len(pts) - 1):
            if s <= dl[i + 1] + 1e-9:
                return pts[i].lerp(pts[i + 1], (s - dl[i]) / max(1e-6, dl[i + 1] - dl[i]))
        return pts[-1]

    def forma(q):
        end = max(.02, L * q)
        h = min(hl, end * .6)
        sh = [(end - h) * i / (N - 4) for i in range(N - 3)]
        rad = [tolsh * min(1, q * 4)] * (N - 3)
        sh += [end - h, end - h, end]
        rad += [hr * min(1, q * 4), hr * min(1, q * 4) * .98, .001]
        co = []
        for s, r in zip(sh, rad):
            p = na(s)
            d = (na(min(L, s + .02)) - na(max(0, s - .02))).normalized()
            x = d.cross(Vector((0, 1, 0)))
            x = x.normalized() if x.length > .05 else Vector((1, 0, 0))
            y = d.cross(x).normalized()
            for a in range(S):
                b = 2 * math.pi * a / S
                co.append(p + (x * math.cos(b) + y * math.sin(b)) * r)
        return co
    faces = [(i * S + a, i * S + (a + 1) % S, (i + 1) * S + (a + 1) % S, (i + 1) * S + a) for i in range(N - 1) for a in range(S)] + [tuple(range(S))]
    m = svet(color, k * .55)
    m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*[c * .5 for c in color], 1)
    o = mesh_obj(ctx, 'стрелка', forma(1), faces, m)
    o.visible_glossy = False

    def upd(t):
        q = out((t - t0) / dur, 3)
        o.hide_render = q < .02
        if o.hide_render:
            return
        o.data.vertices.foreach_set('co', [v for p in forma(q) for v in p])
        o.data.update()
    ctx.per_frame.append(upd)
    return o


# ---------- космос ----------
def zvezdy(ctx, n=420, y=40, seed=2):
    """Звёздное небо: мелкие точки далеко позади. Фон делай почти чёрным: c.world(0.02, (.3, .4, 1))."""
    from scena import ball
    rnd = random.Random(seed)
    mats = [svet((.8, .9, 1), .9), svet((1, .92, .8), .5), svet((.7, .8, 1), .22)]
    base = [ball(ctx, 1, m, 'звезда', sub=1) for m in mats]
    for i in range(n):
        k = 0 if rnd.random() < .1 else 1 if rnd.random() < .4 else 2
        o = copy(ctx, base[k])
        r = (.055, .042, .034)[k] * rnd.uniform(.8, 1.3)
        o.location, o.scale = (rnd.uniform(-20, 20), y + rnd.uniform(0, 4), rnd.uniform(-24, 32)), (r, r, r)
        o.visible_shadow = False
    for o in base:
        o.location = (0, y, -80)


PLANETY = dict(luna=((.045, .045, .05), (.34, .33, .32), 2.2), mars=((.10, .022, .008), (.50, .17, .06), 1.6), venera=((.45, .28, .09), (.85, .66, .34), 1.0),
               merkuriy=((.06, .052, .048), (.30, .26, .23), 2.6))


def planeta(ctx, vid='zemlya', r=1.0, oborot=.12, naklon=.35):
    """Шар планеты: 'zemlya' (моря, суша, снег на полюсах, облака, голубой ореол), 'luna' (кратеры), 'mars', 'venera', 'merkuriy'.
    Материки условные, не карта. Отдаёт группу: двигай её c.animate. Свет один и сильный со стороны Солнца, тогда есть день и ночь."""
    from scena import ball
    m, nt, b = _mat(vid)
    tc = _n(nt, 'TexCoord')
    nz = _n(nt, 'TexNoise', Scale=1.25 if vid == 'zemlya' else PLANETY[vid][2], Detail=10.0, Roughness=.60, Distortion=.25)
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    cr = _n(nt, 'ValToRGB')
    el = cr.color_ramp.elements
    bp = _n(nt, 'Bump', Strength=.35, Distance=.05 * r)
    parts = []
    s = ball(ctx, 1, m, vid, sub=6)
    s.scale = (r, r, r)
    parts.append(s)
    if vid == 'zemlya':
        el[0].position, el[0].color = 0, (.004, .035, .16, 1)
        el[1].position, el[1].color = 1, (.55, .50, .42, 1)
        for p, c_ in ((.47, (.008, .11, .30)), (.505, (.02, .22, .38)), (.515, (.05, .17, .03)), (.60, (.09, .20, .04)), (.70, (.34, .24, .11))):
            e = el.new(p)
            e.color = (*c_, 1)
        nt.links.new(nz.outputs[0], cr.inputs[0])
        sep, mx = _n(nt, 'SeparateXYZ'), _n(nt, 'MixRGB')
        nt.links.new(tc.outputs['Object'], sep.inputs[0])
        pol = _math(nt, 'MULTIPLY', _math(nt, 'SUBTRACT', _math(nt, 'ADD', _math(nt, 'ABSOLUTE', sep.outputs['Z']), _math(nt, 'MULTIPLY', nz.outputs[0], .25)), 1.0), 14.0, zazhat=True)
        nt.links.new(pol, mx.inputs[0])
        nt.links.new(cr.outputs[0], mx.inputs[1])
        mx.inputs[2].default_value = (.85, .9, .95, 1)
        nt.links.new(mx.outputs[0], b.inputs['Base Color'])
        b.inputs['Roughness'].default_value = .5
        # облака отдельной оболочкой
        mo, no, bo = _mat('облака')
        t2, n2 = _n(no, 'TexCoord'), _n(no, 'TexNoise', Scale=2.3, Detail=9.0, Roughness=.62, Distortion=1.1)
        no.links.new(t2.outputs['Object'], n2.inputs['Vector'])
        no.links.new(_math(no, 'MULTIPLY', _math(no, 'SUBTRACT', n2.outputs[0], .52), 5.0, zazhat=True), bo.inputs['Alpha'])
        bo.inputs['Base Color'].default_value, bo.inputs['Roughness'].default_value = (.95, .96, 1, 1), 1
        ob = ball(ctx, 1, mo, 'облака', sub=6)
        ob.scale = (r * 1.012,) * 3
        ob.visible_shadow = False
        parts.append(ob)
        # воздух: голубая кромка
        ma, na, ba = _mat('воздух')
        lw = _n(na, 'LayerWeight', Blend=.28)
        ba.inputs['Base Color'].default_value = (.12, .38, 1, 1)
        ba.inputs['Roughness'].default_value = 1
        na.links.new(_math(na, 'MULTIPLY', _math(na, 'POWER', lw.outputs['Facing'], 2.6), .8, zazhat=True), ba.inputs['Alpha'])
        oa = ball(ctx, 1, ma, 'воздух', sub=6)
        oa.scale = (r * 1.03,) * 3
        oa.visible_shadow = False
        parts.append(oa)
        bp.inputs['Strength'].default_value = .12
    else:
        lo, hi, _ = PLANETY[vid]
        el[0].position, el[0].color, el[1].position, el[1].color = .34, (*lo, 1), .66, (*hi, 1)
        nt.links.new(nz.outputs[0], cr.inputs[0])
        nt.links.new(cr.outputs[0], b.inputs['Base Color'])
        b.inputs['Roughness'].default_value = .95
        if vid in ('luna', 'merkuriy'):          # кратеры: лунки разных размеров настоящей формой
            for q, (k, gl) in enumerate(((26, .055), (90, .026), (260, .012))):
                rnd = random.Random(q + 3)
                for _ in range(k):
                    c0 = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
                    rr = gl * rnd.uniform(1.6, 4.0)
                    for v in s.data.vertices:
                        d = (v.co.normalized() - c0).length / rr
                        if d < 1.5:
                            v.co *= 1 + gl * .55 * ((d * d - 1) if d < 1 else .25 * (1.5 - d))
    nt.links.new(nz.outputs[0], bp.inputs['Height'])
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    g = group(ctx, parts, name=vid)
    for i, o in enumerate(parts):
        ctx.animate(o, lambda t, i=i: dict(rot=(naklon, 0, (oborot + .03 * (i == 1)) * t)))
    return g


def na_linii(a, b, k):
    """Точка на прямой от a к b: k=0 это a, 1 это b, 1.5 дальше за b. Солнце, Луна и Земля при затмении стоят на одной прямой:
    задай две точки, третью считай отсюда, а не на глаз."""
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def ten_konus(ctx, ot, do, r0, r1, t0=0.0, sila=.55):
    """Конус тени в пространстве от шара (центр ot, радиус r0) до места падения (do, радиус r1): тёмный, полупрозрачный, проступает с t0."""
    o = tube(ctx, [na_linii(ot, do, i / 12) for i in range(13)], [r0 + (r1 - r0) * i / 12 for i in range(13)], None, 40, 'тень')
    m, nt, b = _mat('тень')
    b.inputs['Base Color'].default_value = (0, 0, .01, 1)
    b.inputs['Roughness'].default_value = 1
    b.inputs['Specular IOR Level'].default_value = 0
    o.data.materials.append(m)
    o.visible_shadow = False
    ctx.per_frame.append(lambda t: setattr(b.inputs['Alpha'], 'default_value', sila * ease((t - t0) / .6)))
    return o


def kosmos(ctx, solntse, tsel, r=1.0, sila=5.0, zapol=60):
    """Готовая сцена космоса: чёрное небо, звёзды, Солнце с ореолом в точке solntse (радиус r) и свет от него на tsel, слабый
    заполняющий свет от камеры, чтобы ночная сторона читалась. Ставь тела в одной плоскости (y=0): тогда видно и день, и ночь."""
    from scena import ball
    ctx.world(.03, (.3, .4, 1))
    zvezdy(ctx)
    s = ball(ctx, 1, svet((1, .50, .06), 1.35), 'солнце', sub=5)
    s.location, s.scale = solntse, (r, r, r)
    s.visible_shadow = False          # иначе шар Солнца заслоняет собственный свет
    m, nt, b = _mat('ореол')
    tc, ln = _n(nt, 'TexCoord'), nt.nodes.new('ShaderNodeVectorMath')
    ln.operation = 'LENGTH'
    nt.links.new(tc.outputs['Object'], ln.inputs[0])
    kr = _math(nt, 'SUBTRACT', 1.0, ln.outputs['Value'], zazhat=True)
    nt.links.new(_math(nt, 'MULTIPLY', _math(nt, 'POWER', kr, 2.4), 1.5, zazhat=True), b.inputs['Alpha'])
    b.inputs['Base Color'].default_value = (0, 0, 0, 1)
    b.inputs['Emission Color'].default_value = (1, .38, .04, 1)
    b.inputs['Emission Strength'].default_value = 1.0
    o = mesh_obj(ctx, 'ореол', [(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1)], [(0, 1, 2, 3)], m, smooth=False)
    o.visible_shadow = o.visible_diffuse = False
    o.location, o.scale = Vector(solntse) + Vector((0, r * .2, 0)), (r * 2.5,) * 3
    d = bpy.data.lights.new('солнечный свет', 'SUN')
    d.energy, d.angle, d.color = sila, .01, (1, .96, .90)
    l = ctx.add(bpy.data.objects.new('солнечный свет', d))
    l.rotation_euler = (Vector(tsel) - Vector(solntse)).to_track_quat('-Z', 'Y').to_euler()
    f = bpy.data.lights.new('заполняющий', 'SUN')
    f.energy, f.color, f.angle = zapol / 100, (.45, .62, 1), .5
    fl = ctx.add(bpy.data.objects.new('заполняющий', f))
    fl.rotation_euler = (1.45, 0, 0)
    return s

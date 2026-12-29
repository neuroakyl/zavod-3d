"""Пример: реклама товара, 4 сцены, 12 секунд. Копируй этот файл и меняй предметы, цвета и слова."""
import math
import os

import etiketka as et

TMP = os.path.join(os.getcwd(), 'out', 'kartinki')
os.makedirs(TMP, exist_ok=True)
p = lambda n: os.path.join(TMP, n)

HONEY = (1.0, 0.42, 0.015)


def bal_label():
    return et.label(p('bal.png'), 'ТОО БАЛЫ', 'ЖАЙЛОО ГҮЛҮ  •  500 г', art=et.mountains)


# 1. Банка падает, вокруг корона мёда
def upala(c):
    from scena import backdrop, clamp, drops, jar, lamp, liquid, noise, out, product_light, splash, spring, studio_env, wet_floor
    backdrop(c, (1.0, 0.50, 0.04), (0.035, 0.006, 0.0), center=(0.5, 0.30), size=0.27, strength=1.15)   # пятно за банкой, верх тёмный: титры читаются
    wet_floor(c, (0.07, 0.018, 0.002))
    product_light(c, warm=(1, .84, .55))
    honey = liquid(HONEY, 0.7, glow=0.03, body=.0)   # фон своего оттенка: body=0, иначе мёд уходит в персиковый
    j = jar(c, honey, bal_label())
    T = 0.42

    def fall(t):
        k = clamp(t / T)
        z = 2.0 * (1 - k * k)                 # с первого кадра банка уже видна: пустое начало листают
        q = max(0, t - T)
        z += 0.22 * abs(math.sin(q * 9)) * math.exp(-q * 6) if q else 0
        return dict(loc=(0.3 * (1 - k), 0, z), rot=(0.55 * (1 - k) + 0.05 * math.sin(q * 14) * math.exp(-q * 4), 0.22 * (1 - k), -0.9 * (1 - out(t / 1.2)) + 0.05 * t))
    c.animate(j, fall)
    c.geroy(j, 'банка')
    thin = liquid(HONEY, 2.2, glow=0.04, body=.0)
    splash(c, thin, at=T - 0.03, r0=1.25, h=1.5)
    drops(c, thin, 46, at=T)
    c.camera(lambda t: ((0.25 * noise(t), -13.4 + 0.55 * t, 2.5), (0, 0, 2.05 - 0.06 * t)), lens=62)


# 2. Джайлоо: трава, цветы, юрта, горы
def jailoo(c):
    import random
    from scena import backdrop, ball, by_height, copy, flower, grass, jar, lamp, lathe, liquid, mesh_obj, noise, smooth_profile, solid, wet_floor
    c.world(0.55, (0.55, 0.75, 1.0))
    backdrop(c, (0.55, 0.82, 1.0), (0.01, 0.07, 0.34), y=30, center=(0.5, 0.14), size=0.30, strength=1.0, wh=(60, 60), z=14)   # небо темнеет кверху: титры на синем
    rnd = random.Random(4)
    # горы со снегом
    snow = by_height((0.09, 0.20, 0.27), (0.93, 0.97, 1.0), 2.5, .3)
    for x, y, w, h, s in ((-6, 26, 9, 5.0, 1), (5, 27, 10, 5.4, 2), (13, 25, 8, 4.4, 3), (-15, 27, 9, 5.0, 4)):   # вершины ниже титров
        n = 90
        vs, fs = [], []
        r2 = random.Random(s)
        ph = [r2.uniform(0, 6) for _ in range(6)]
        for a in range(n + 1):
            for b in range(n + 1):
                u, v = a / n * 2 - 1, b / n * 2 - 1
                d = max(0, 1 - math.hypot(u, v))
                rg = sum(abs(math.sin((u * (2 + 1.7 * k) + v * (3 - k * .5)) * 1.9 + ph[k])) / (1.3 + k * 1.1) for k in range(6)) / 2.0
                vs.append((x + u * w, y + v * 4, h * d ** 1.1 * (0.66 + 0.45 * rg)))
        for a in range(n):
            for b in range(n):
                q = a * (n + 1) + b
                fs.append((q, q + n + 1, q + n + 2, q + 1))
        mesh_obj(c, 'гора', vs, fs, snow, smooth=False)
    ground = mesh_obj(c, 'луг', [(-40, -8, 0), (40, -8, 0), (40, 30, 0.6), (-40, 30, 0.6)], [(0, 1, 2, 3)], solid((0.13, 0.36, 0.04), 0.9), smooth=False)
    # юрта вдали
    felt, red, dark = solid((0.93, 0.90, 0.83), 0.9), solid((0.72, 0.06, 0.05), 0.7), solid((0.25, 0.1, 0.04), 0.7)
    yp = (4.6, 15.5, 0.3)
    for o in (lathe(c, 'юрта', smooth_profile([(1.75, 0), (1.8, 0.1), (1.8, 1.35), (1.65, 1.6), (0.9, 2.25), (0.35, 2.5), (0, 2.55)], 4), felt, 48),
              lathe(c, 'узор', [(1.83, 1.12), (1.83, 1.36)], red, 48), lathe(c, 'түндүк', [(0.42, 2.44), (0.36, 2.56), (0, 2.62)], red, 24)):
        o.location = yp
    door = mesh_obj(c, 'дверь', [(-.38, -1.86, 0), (.38, -1.86, 0), (.38, -1.86, 1.15), (-.38, -1.86, 1.15)], [(0, 1, 2, 3)], red, smooth=False)
    door.location, door.rotation_euler = yp, (0, 0, -0.35)
    # трава и цветы
    g = grass(c, 1500, 2.4, (0.25, 0.75), (0.16, 0.46, 0.03))
    g.location = (0, 2.8, 0)
    for x, y, a in ((-4.4, 2.6, 1), (4.4, 2.8, 2), (0, 7, 3), (-4.6, 7, 4), (4.6, 7.2, 5), (-3.2, -1.2, 2.2), (3.3, -1.1, .7), (0, -2.6, 1.4)):
        k = copy(c, g)
        k.location, k.rotation_euler = (x, y, 0), (0, 0, a)
        if y < 0:
            k.scale = (.75, .75, .62)
    kinds = [flower(c, (1, 1, 1), seed=1), flower(c, (1.0, 0.30, 0.42), (1, .75, .1), 9, .36, 2), flower(c, (1.0, 0.60, 0.02), (.45, .16, .02), 12, .34, 3), flower(c, (0.36, 0.22, 0.95), (1, .8, .2), 8, .32, 4)]
    for o in kinds:
        o.location = (0, -40, 0)
    spots = [(-1.75, -1.0, .75), (-2.35, -.2, 1.2), (1.8, -1.1, .7), (2.35, -.3, 1.15), (-1.35, -1.75, .42), (1.35, -1.9, .4), (.3, -2.1, .36), (-.55, -2.0, .4)]
    spots += [(rnd.uniform(-6, 6), rnd.uniform(1.6, 9), rnd.uniform(.55, 1.0)) for _ in range(70)]
    stem = solid((0.10, 0.34, 0.03), 0.6)
    for i, (x, y, z) in enumerate(spots):
        f = copy(c, kinds[(i * 7) % 4 if i > 7 else i % 4])
        s = 1.0 if i > 7 else 1.05
        tilt = (rnd.uniform(.5, 1.0), rnd.uniform(-.3, .3), rnd.uniform(-.6, .6))
        c.animate(f, lambda t, x=x, y=y, z=z, i=i, tilt=tilt, s=s: dict(loc=(x + .06 * noise(t, i), y, z), rot=(tilt[0] + .08 * noise(t, i + 3), tilt[1], tilt[2]), scale=s))
        st = lathe(c, 'стебель', [(.018, 0), (.014, z)], stem, 6)
        st.location = (x, y + .03, 0)
    # пчёлы
    yel, blk, wing = solid((1, .62, .02), .5), solid((.03, .02, .02), .5), solid((.9, .95, 1), .2)
    for k in range(3):
        parts = [ball(c, .13, yel, squash=.8, sub=2), ball(c, .085, blk, sub=2)]
        parts[0].scale = (1.45, 1, 1)
        parts[1].location = (.17, 0, .02)
        for q in (-.07, .06):
            r_ = lathe(c, 'полоска', [(.128, -.022), (.128, .022)], blk, 20)
            r_.rotation_euler, r_.location, r_.scale = (0, math.pi / 2, 0), (q, 0, 0), (.82, 1, 1)
            parts.append(r_)
        for sd in (-1, 1):
            w_ = ball(c, .13, wing, squash=.08, sub=2)
            w_.location, w_.scale = (-.02, sd * .12, .13), (.6, 1.1, 1)
            c.animate(w_, lambda t, sd=sd: dict(rot=(sd * (.5 + .5 * math.sin(t * 70)), 0, 0)))
            parts.append(w_)
        from scena import group
        b = group(c, parts)
        c.animate(b, lambda t, k=k: dict(loc=((-2.1 + 1.5 * t, 2.2 - 1.3 * t, 1.6 + .6 * t)[k] + .15 * noise(t * 2, k), -1.5 + .4 * k, (2.9, 2.3, 3.45)[k] + .22 * noise(t * 2.2, k + 5)),
                                         rot=(0, .15 * noise(t * 3, k), (0, math.pi, .3)[k]), scale=.95))
    lamp(c, (-6, -8, 11), (0, 0, 1.5), (3, 3), 1500, (1, .93, .8))
    lamp(c, (6, -3, 5), (0, 0, 1.6), (1, 6), 380)
    lamp(c, (-5, 1, 4), (0, 0, 1.6), (1, 6), 420, (1, .95, .85))
    lamp(c, (0, 14, 16), (0, 18, 0), (18, 10), 5200, (1, .97, .9))
    j = jar(c, liquid(HONEY, 0.5, glow=.10, body=.5), bal_label())
    c.animate(j, lambda t: dict(loc=(0, 0, 0.05), rot=(0, 0, -.18 + .13 * t)))
    c.geroy(j, 'банка')
    c.camera(lambda t: ((1.9 - 1.35 * t, -12.2 + .35 * t, 2.6), (.05, 0, 2.05)), lens=62)


# 3. Мёд стекает с деревянной ложки
def kashyk(c):
    from scena import backdrop, copy, flower, float_around, lathe, liquid, mix, noise, out, product_light, smooth_profile, solid, tube, wood, lamp, group
    backdrop(c, (0.70, 0.30, 0.03), (0.03, 0.006, 0.0), center=(0.5, 0.40), size=0.22, strength=1.0)   # тёмный янтарь: мёд горит на нём
    bk = lamp(c, (0, 4.0, 2.2), (0, 0, 2.2), (2.0, 4.5), 1100, (1, .6, .2))   # контровой: струя светится
    bk.visible_glossy = False                                       # но в озере мёда белым прямоугольником не отражается
    lamp(c, (-4.6, -3, 4), (0, 0, 2.4), (1.2, 7), 520)
    lamp(c, (4.6, -2, 4), (0, 0, 2.4), (.8, 7), 420)
    for q in (lamp(c, (0, 5, 6), (0, 0, 2), (6, 3), 520, (1, .8, .5)), lamp(c, (0, -5, 7), (0, 0, 1), (5, 3), 300, (1, .85, .55))):
        q.visible_glossy = q.visible_transmission = False   # светят, но прямоугольником в мёде не отражаются
    honey = liquid(HONEY, 1.3, glow=.05)
    # ложка-веретено для мёда
    prof = [(0, 0)]
    for i in range(6):
        z, r = .10 + i * .26, (.46, .62, .70, .70, .62, .46)[i]
        prof += [(r * .62, z - .075), (r, z - .05), (r + .03, z), (r, z + .05), (r * .62, z + .075)]
    prof += [(.2, 1.62), (.13, 1.85), (.115, 2.4), (.12, 4.6), (.16, 4.9), (0, 5.0)]
    stick = lathe(c, 'ложка', prof, wood(), 64)
    coat = lathe(c, 'мёд на ложке', smooth_profile([(0, -.12), (.32, -.10), (.60, .08), (.74, .45), (.78, .85), (.72, 1.18), (.55, 1.42), (.34, 1.56), (.16, 1.62), (.12, 1.6)], 5), honey, 72,
                 wobble=lambda a, z: .035 * math.sin(a * 3 + z * 5) + .02 * math.sin(a * 5 - z * 3))
    sp = group(c, stick, coat)
    sp.rotation_mode = 'ZYX'            # сначала крутится вокруг себя, потом наклон: ручка уходит вбок и не лезет под титры
    c.animate(sp, lambda t: dict(loc=(-.55 + .04 * noise(t), 0, 2.75 + 1.0 * (1 - out(t / .5))), rot=(-.12, .95, 1.1 * t)))
    # струя: тонкая книзу, у чаши закручивается
    n = 60
    base = tube(c, [(0, 0, 3 - i * .05) for i in range(n)], [.05] * n, honey, 14, 'струя')
    from mathutils import Vector

    def flow(t):
        grow = out((t - .2) / .5, 2)
        base.hide_render = t < .22
        co = []
        for i in range(n):
            u = i / (n - 1) * grow
            z = 2.78 - 2.42 * u
            r = .30 * math.exp(-u * 9) + .075 + .02 * math.sin(u * 14 - t * 9) * u + (.05 * (1 if i > n - 6 and grow < 1 else 0))
            sw = .16 * max(0, u - .72) / .28
            x, y = sw * math.cos(t * 7 - u * 9), sw * math.sin(t * 7 - u * 9)
            for k in range(14):
                a = 2 * math.pi * k / 14
                co += [x + r * math.cos(a), y - r * math.sin(a), z]
        base.data.vertices.foreach_set('co', co)
        base.data.update()
    c.per_frame.append(flow)
    # озеро мёда с кругами
    R, S = 90, 120
    rs = [4.2 * (j / R) ** 1.35 for j in range(R + 1)]
    pool = lathe(c, 'озеро', [(r, .2) for r in reversed(rs)] + [(0, -.6), (4.2, -.6)], solid((.34, .085, .001), .12, 0, 1.0), S, close=True)
    vs = [(math.hypot(v.co.x, v.co.y), v.co.x, v.co.y, v.co.z) for v in pool.data.vertices]

    def wave(t):
        q = max(0, t - .62)
        co = []
        for r, x, y, z in vs:
            if z > 0:
                z = .2 + .26 * min(1, q * 1.6) * math.exp(-(r / .42) ** 2) + .05 * min(1, q * 2) * math.exp(-r * .8) * math.cos(r * 7.5 - t * 7.5)
            co += [x, y, z]
        pool.data.vertices.foreach_set('co', co)
        pool.data.update()
    c.per_frame.append(wave)
    float_around(c, lambda: flower(c, (1, 1, 1), seed=1), 9, r=(1.5, 2.4), z=(1.0, 3.9), size=(.7, 1.15), y=(-.6, 2.2), spin=.9)
    c.camera(lambda t: ((-.9 + .5 * t, -11.4 + .5 * t, 4.0), (0, 0, 3.15)), lens=62, focus=11.0, fstop=1.6)


# 4. Любой товар: банка, бутылка, напиток, телефон, коробка
def tovar(c):
    from scena import backdrop, bottle, box, can, clamp, float_around, group, jar, liquid, noise, out, phone, podium, product_light, solid, spring, wet_floor, ball, picture, plane_picture
    from PIL import Image, ImageDraw
    from scena import studio_env
    studio_env(c, sila=.5)                                           # блики на стекле и жести; пол здесь тёмный, полосы в нём не мешают
    backdrop(c, (0.10, 0.36, 1.0), (0.008, 0.018, 0.17), center=(0.5, 0.31), size=0.30, strength=1.1)
    wet_floor(c, (0.012, 0.03, 0.14))
    product_light(c, h=2.0, key=620, rim=480, back=380)
    # экран телефона
    im = Image.new('RGB', (670, 1430), (250, 250, 252))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 670, 150), fill=(255, 90, 40))
    d.text((335, 92), 'ДҮКӨН', font=et.font(62, 900), fill='white', anchor='mm')
    for k, (q, nm) in enumerate((((255, 190, 60), 'БАЛ'), ((80, 190, 240), 'СУУ'), ((235, 70, 80), 'ЧАЙ'), ((150, 100, 240), 'БЕЛЕК'))):
        x, y = 40 + (k % 2) * 305, 200 + (k // 2) * 430
        d.rounded_rectangle((x, y, x + 285, y + 390), 34, fill=(236, 238, 244))
        d.rounded_rectangle((x + 55, y + 45, x + 230, y + 250), 30, fill=q)
        d.text((x + 142, y + 318), nm, font=et.font(50, 800), fill=(40, 40, 60), anchor='mm')
    d.rounded_rectangle((60, 1140, 610, 1290), 60, fill=(30, 200, 90))
    d.text((335, 1215), 'ЗАКАЗ', font=et.font(74, 900), fill='white', anchor='mm')
    im.save(p('ekran.png'))
    l_can = et.label(p('chai.png'), 'МУЗДАК ЧАЙ', 'ЛИМОН  •  0,33 л', (228, 36, 52), (255, 255, 255), (255, 206, 40), size=(2200, 890), tw=.27, art=lambda d, w, h: [d.ellipse((w / 2 + x - 90, 150, w / 2 + x + 90, 330), fill=(255, 206, 40)) for x in (-230, 0, 230)])
    l_bot = et.label(p('suu.png'), 'ТОО СУУ', 'ТАЗА  •  0,5 л', (240, 250, 255), (10, 60, 170), (20, 130, 230), size=(2460, 600), art=et.mountains)
    gift, ribbon = solid((0.62, 0.10, 0.85), .35, 0, .5), solid((1.0, .72, .10), .3, .7, .3)
    bx = group(c, box(c, (1.7, 1.7, 1.45), gift, .06), box(c, (1.82, 1.82, .34), gift, .05), box(c, (.3, 1.86, 1.86), ribbon, .02), box(c, (1.86, .3, 1.86), ribbon, .02))
    kids = bx.children
    kids[0].location, kids[1].location, kids[2].location, kids[3].location = (0, 0, .73), (0, 0, 1.6), (0, 0, .90), (0, 0, .90)
    for sx in (-1, 1):
        lp = ball(c, .34, ribbon, squash=.62)
        lp.location, lp.rotation_euler, lp.scale, lp.parent = (sx * .32, 0, 2.02), (0, -sx * .5, 0), (1, .5, 1), bx
    items = [
        (jar(c, liquid(HONEY, .5, glow=.12, body=.6), bal_label()), (0, -.4, 0), -.9, 1.0, .06),
        (bottle(c, liquid((.35, .80, 1.0), .25), l_bot), (-1.55, 1.2, 0), 0.55, 1.1, .16),
        (can(c, l_can), (1.5, -.95, 0), 0.80, .72, -.12),
        (phone(c, p('ekran.png')), (1.62, 1.35, 2.0), 1.05, 1.38, -.22),
        (bx, (-1.55, -.85, 0), 1.30, .66, .42),
    ]
    for o, pos, t0, s, r in items:
        c.animate(o, lambda t, pos=pos, t0=t0, s=s, r=r: dict(
            loc=(pos[0], pos[1], pos[2] + 1.6 * (1 - spring(t - t0, 1.6, 6)) * (t > t0)), rot=(0, 0, r + 1.3 * (1 - out((t - t0) / .8)) + .10 * math.sin(t * 1.3 + pos[0])),
            scale=max(1e-3, s * min(1.12, spring(t - t0, 2.0, 7)))))
    conf = [solid(q, .4, 0, .3) for q in ((1, .75, .1), (1, .25, .3), (.2, .85, .5))]
    for k, m in enumerate(conf):
        float_around(c, lambda m=m: ball(c, .09, m, sub=2), 9, r=(.6, 3.2), z=(.8, 4.2), size=(.5, 1.3), seed=20 + k, y=(.5, 3.5))
    c.camera(lambda t: ((.5 * math.sin(t * .5) - .1, -13.0 - 4.4 * out(t / 1.9), 3.1), (.06, 0, 2.35 + .35 * out(t / 1.9))), lens=62)


SCENES = [
    dict(scena=upala, smaz=True, sec=2.75, golos='Тоонун балы.', titry=dict(lines=['ТООНУН', '*БАЛЫ'], size=170, y=190), t0=.42, step=.34,
         zvuki=[(0.0, 'whoosh', .5), (.42, 'hit', .75), (.44, 'splash', .6)]),
    dict(scena=jailoo, sec=2.75, golos='Жайлоонун гүлүнөн.', titry=dict(lines=['ЖАЙЛООНУН', '*ГҮЛҮНӨН'], size=140, y=200), t0=.15, step=.42,
         zvuki=[(0, 'whoosh', .4), (.6, 'shine', .25)]),
    dict(scena=kashyk, sec=3.0, golos='Бир кашыкта — бүтүн жай.', titry=dict(lines=['БИР КАШЫКТА', '*БҮТҮН *ЖАЙ'], size=108, y=170), t0=.15, step=.34,
         zvuki=[(0, 'whoosh', .4), (.65, 'splash', .28)]),
    dict(scena=tovar, sec=4.0, golos='Сен да товарыңды ушинтип көрсөт!', titry=dict(lines=['СЕН ДА', '*ТОВАРЫҢДЫ', 'УШИНТИП КӨРСӨТ!'], size=124, y=170), t0=.15, step=.30,
         zvuki=[(0, 'whoosh', .4), (.57, 'pop', .4), (.82, 'pop', .4), (1.07, 'pop', .4), (1.32, 'pop', .4), (1.7, 'shine', .3)]),
]
TAIL = 1.7

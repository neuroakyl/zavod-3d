"""Образец урока: как извергается вулкан. 4 сцены, 12 секунд. Одна фраза = одна сцена = одна мысль."""
from scena import *
from urok import *


def nebo(c, niz, verh, z=7.5):
    c.world(.12, niz)
    backdrop(c, niz, verh, y=16, center=(.5, .34), size=.34, wh=(46, 46), z=z)


# 1. Хук: извержение в сумерках
def izverzhenie(c):
    nebo(c, (.62, .13, .035), (.012, .008, .03))
    gora(c, lava_ot=-.9, lava_za=2.6, potoki=(-1.75, -1.25, -2.0, -.75))
    dym(c, (0, .2, 3.7), vysota=2.1, shirina=1.2, n=60, r=(.34, .85), snizu=((.55, .10, .01), 3.5, 5.2))
    iskry(c, (0, 0, 3.7), vverh=(2.6, 5.0), storona=1.6)
    lamp(c, (-7, -5, 6), (0, 0, 2), (3, 5), 900, (.55, .65, 1))
    lamp(c, (0, -1.6, 5.2), (0, 0, 2.5), (1.4, 1.4), 260, (1, .28, .05))
    lamp(c, (7, 3, 6), (0, 0, 2.5), (2, 6), 900, (1, .42, .15))
    c.camera(lambda t: ((1.3 - .5 * t, -15.2 + .55 * t, 3.0), (0, 0, 4.35)), lens=52)


# 2. Разрез: где сидит магма
def pod_zemley(c):
    nebo(c, (.10, .30, .55), (.006, .02, .08))
    razrez(c, podyom=lambda t: .12 + .03 * t)
    lamp(c, (-6, -8, 8), (0, 0, 0), (5, 5), 1500, (1, .95, .88))
    lamp(c, (6, -6, 3), (0, 0, -1), (2, 6), 500, (.6, .75, 1))
    lamp(c, (0, -2.0, -2.5), (0, 1, -2.5), (3, 1.2), 90, (1, .25, .04))
    c.metka('МАГМА', (.35, 0, -2.5), sdvig=(210, 250), t0=.9)
    c.camera(lambda t: ((3.0 - .8 * t, -17.5 + .3 * t, 1.9), (0, 0, 1.55)), lens=50)


# 3. Газ толкает магму вверх
def podyom(c):
    nebo(c, (.30, .12, .42), (.02, .008, .06))
    up = lambda t: .16 + .86 * ease((t - .25) / 2.1)
    razrez(c, podyom=up)
    puz = solid((1, .62, .16), .12, coat=1, emit=.35)
    base = ball(c, 1, puz, 'пузырь', sub=3)
    rnd = random.Random(4)
    for i in range(34):
        o = base if i == 0 else copy(c, base)
        x0, ph, r = rnd.uniform(-1, 1), rnd.random(), rnd.uniform(.05, .13)

        def f(t, x0=x0, ph=ph, r=r):
            u = (t * .55 + ph) % 1.0
            z = -2.9 + 1.7 * u if u < .5 else -2.05 + (u - .5) * 2 * (.2 + 5.6 * up(t))
            w = 1.35 * x0 * (1 - ease(u / .5)) + .10 * x0
            return dict(loc=(w, .16, z), scale=r * clamp(u * 8) * clamp((1 - u) * 8) * (1 - .35 * u))
        c.animate(o, f)
    strelka(c, [(-.95, -.35, -.9), (-.95, -.35, 1.0)], (1, .85, .2), t0=.5)
    strelka(c, [(.95, -.35, -.9), (.95, -.35, 1.0)], (1, .85, .2), t0=.65)
    lamp(c, (-6, -8, 8), (0, 0, 0), (5, 5), 1300, (1, .92, .9))
    lamp(c, (6, -6, 3), (0, 0, -1), (2, 6), 600, (.75, .6, 1))
    c.metka('ГАЗ', (-.9, 0, -2.3), sdvig=(-190, 320), t0=.35, cvet=(255, 220, 60))
    c.camera(lambda t: ((-2.6 + .8 * t, -17.2 + .4 * t, 1.9), (0, 0, 1.55)), lens=50)


# 4. Вышла наружу: это уже лава
def lava_naruzhu(c):
    nebo(c, (.05, .30, .36), (.004, .02, .04))
    gora(c, lava_ot=-.2, lava_za=2.4, potoki=(-1.72, -1.2, -2.25))
    dym(c, (0, .2, 3.7), vysota=1.8, shirina=1.0, n=50, r=(.35, .85), snizu=((.5, .10, .01), 3.5, 4.9), seed=7)
    iskry(c, (0, 0, 3.7), n=80, vverh=(2.2, 4.2), storona=1.3, seed=6)
    lamp(c, (-7, -6, 8), (0, 0, 2), (4, 5), 1700, (.8, .92, 1))
    lamp(c, (7, 2, 6), (0, 0, 2.5), (2, 6), 700, (1, .5, .2))
    lamp(c, (0, -1.6, 5.2), (0, 0, 2.5), (1.4, 1.4), 220, (1, .28, .05))
    c.metka('ЛАВА', (-.22, -2.2, 1.85), sdvig=(300, 250), t0=1.2, cvet=(255, 220, 60))
    c.camera(lambda t: ((-2.2 + .5 * t, -14.6 + .35 * t, 3.6), (0, 0, 4.1)), lens=52)


SCENES = [
    dict(scena=izverzhenie, sec=2.9, golos='Жанар тоо кантип атылат?', titry=dict(lines=['ЖАНАР ТОО', 'КАНТИП *АТЫЛАТ?'], size=104, y=170), t0=.12, step=.26,
         zvuki=[(0, 'hit', .8), (.05, 'whoosh', .5)], luchi={'gotovo': 10}),
    dict(scena=pod_zemley, sec=2.9, golos='Жер астында ысык магма бар.', titry=dict(lines=['ЖЕР АСТЫНДА', 'ЫСЫК *МАГМА БАР'], size=104, y=170), t0=.12, step=.28,
         zvuki=[(0, 'whoosh', .4), (.9, 'pop', .4)]),
    dict(scena=podyom, sec=3.0, golos='Газ аны өйдө түртөт.', titry=dict(lines=['ГАЗ АНЫ', '*ӨЙДӨ ТҮРТӨТ'], size=128, y=170), t0=.12, step=.32,
         zvuki=[(0, 'whoosh', .4), (.5, 'pop', .4)]),
    dict(scena=lava_naruzhu, sec=3.2, golos='Сыртка чыкса, ал лава!', titry=dict(lines=['СЫРТКА ЧЫКСА', 'АЛ — *ЛАВА!'], size=108, y=170), t0=.12, step=.30,
         zvuki=[(0, 'hit', .6), (1.2, 'shine', .3)]),
]
TAIL = 1.6

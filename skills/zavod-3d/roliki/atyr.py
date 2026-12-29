"""Пример дорогой предметной рекламы: духи, 4 сцены, 12 секунд. Приёмы из priemy.py: проявление из глины, сборка, облёт.
Меняешь товар: другой предмет, этикетка, цвета фона и слова."""
import os

import etiketka as et
from priemy import iz_gliny, oblet, sborka, svet_predmet
from scena import backdrop, flakon, liquid, studio_env, wet_floor
from urok import pshik

TMP = os.path.join(os.getcwd(), 'out', 'kartinki')
os.makedirs(TMP, exist_ok=True)
SOK = lambda: liquid((1.0, .50, .08), .8, glow=.02, body=.55)      # на цветном фоне body больше нуля, иначе жидкость берёт цвет фона


def yarlyk():
    return et.label(os.path.join(TMP, 'atyr.png'), 'АЙПЕРИ', 'АТЫР  •  50 мл', size=(1350, 1000), tw=.8, bg=(250, 240, 226), main=(16, 60, 44), accent=(178, 120, 36))


def zal(c, svetlo, temno, pol):
    backdrop(c, svetlo, temno, center=(.5, .32), size=.27)
    wet_floor(c, pol)
    studio_env(c, sila=.35)


IZUMRUD = ((.05, .28, .20), (.002, .012, .010), (.003, .020, .014))
ZOLOTO = ((.55, .24, .05), (.018, .006, .002), (.030, .010, .002))


# 1. Серая форма, снизу вверх проходит свет, и она становится настоящей
def hook(c):
    zal(c, *IZUMRUD)
    f = flakon(c, SOK(), yarlyk())
    svet_predmet(c, f)
    iz_gliny(c, f, t0=.25, sec=1.35)
    oblet(c, f, ot=-34, do=10)
    c.geroy(f, 'флакон')


# 2. Детали сходятся
def detali(c):
    zal(c, *ZOLOTO)
    f = flakon(c, SOK(), yarlyk())
    svet_predmet(c, f)
    oblet(c, f, ot=30, do=-10, krupno=.80)
    d = {o.name.split('.')[0]: o for o in f.children}
    sborka(c, [(d['шейка'], (0, 0, 1.0)), (d['этикетка'], (-.5, -1.5, .2)), (d['колпачок'], (0, 0, 1.75))], t0=.15)


# 3. Пшик: туман летит через кадр
def chachuu(c):
    zal(c, *IZUMRUD)
    f = flakon(c, SOK(), yarlyk(), kolpachok=False)
    f.location = (-.85, 0, 0)
    svet_predmet(c, f)
    pshik(c, (-.59, 0, 2.72), (1, -.1, .12), at=.30, dlina=2.3)
    c.geroy(f, 'флакон')
    c.camera(lambda t: ((1.6 - .35 * t, -13.4 + .5 * t, 2.5), (0, 0, 2.35)), lens=62)


# 4. Крупно, спокойно, имя
def final(c):
    zal(c, *ZOLOTO)
    f = flakon(c, SOK(), yarlyk())
    svet_predmet(c, f, sila=1.1)
    oblet(c, f, ot=-22, do=0, sec=2.4, krupno=1.06, blizhe=1.3)
    c.geroy(f, 'флакон')


SCENES = [
    dict(scena=hook, sec=2.8, golos='Бул жөн эле атыр эмес.', titry=dict(lines=['БУЛ ЖӨН ЭЛЕ', '*АТЫР *ЭМЕС'], size=112, y=170), t0=.20, step=.30,
         zvuki=[(0, 'whoosh', .4), (.3, 'shine', .35)]),
    dict(scena=detali, sec=2.8, golos='Ар бир бөлүгү так.', titry=dict(lines=['АР БИР', '*БӨЛҮГҮ *ТАК'], size=118, y=170), t0=.15, step=.32,
         zvuki=[(0, 'whoosh', .4), (1.2, 'pop', .4), (1.65, 'hit', .55)]),
    dict(scena=chachuu, sec=2.8, golos='Бир чачсаң, маанай башка.', titry=dict(lines=['БИР ЧАЧСАҢ', '*МААНАЙ *БАШКА'], size=108, y=170), t0=.10, step=.34,
         zvuki=[(0, 'whoosh', .3), (.3, 'splash', .25)]),
    dict(scena=final, sec=3.6, golos='Айпери. Өзүңө белек кыл.', titry=dict(lines=['*АЙПЕРИ', 'ӨЗҮҢӨ БЕЛЕК КЫЛ'], size=108, y=170), t0=.15, step=.40,
         zvuki=[(0, 'whoosh', .4), (.2, 'hit', .5), (1.5, 'shine', .3)]),
]
TAIL = 1.6

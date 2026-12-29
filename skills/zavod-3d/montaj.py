"""Титры, звук и сборка готового mp4 (Pillow + ffmpeg)."""
import json
import math
import os
import shutil
import subprocess
import wave

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from etiketka import font

W, H = 1080, 1920
SR = 44100
YELLOW = (255, 220, 60)


def _ffmpeg():
    if shutil.which('ffmpeg'):
        return 'ffmpeg'
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


FFMPEG = _ffmpeg()


# ---------- цвет ----------
_VIN = None


def grade(im, n=0, glow=.30, vignette=.38, kino=True):
    """Постобработка «кино» (слои 4 и 6 из шести: свечение и цвет), считается за доли секунды на кадр, без видеокарты.
    Ореол бликов в три размера, мягкая S-кривая, холодные тени и тёплые света, хроматика по краям, виньетка, живое зерно.
    n: номер кадра (зерно меняется от кадра к кадру). kino=False: только старое свечение и виньетка."""
    global _VIN, _GRAIN
    if _VIN is None:
        y, x = np.mgrid[0:H, 0:W]
        d = np.sqrt(((x - W / 2) / (W * .78)) ** 2 + ((y - H * .52) / (H * .62)) ** 2)
        _VIN = (1 - vignette * np.clip(d - .35, 0, 1) ** 1.6).astype(np.float32)[..., None]
    if not kino:
        sm = im.resize((W // 6, H // 6), Image.BILINEAR).point(lambda v: max(0, v - 205) * 5)
        bl = sm.filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.BILINEAR).point(lambda v: int(v * glow))
        return Image.fromarray((np.asarray(ImageChops.screen(im, bl), np.float32) * _VIN).astype(np.uint8))
    # хроматика: красный чуть шире, синий чуть уже, заметно только у краёв кадра
    r_, g_, b_ = im.split()
    def sc(ch, k):
        w2, h2 = round(W * k), round(H * k)
        c = ch.resize((w2, h2), Image.BILINEAR)
        if k >= 1:
            x0, y0 = (w2 - W) // 2, (h2 - H) // 2
            return c.crop((x0, y0, x0 + W, y0 + H))
        o = ch.copy()
        o.paste(c, ((W - w2) // 2, (H - h2) // 2))
        return o
    im = Image.merge('RGB', (sc(r_, 1.0016), g_, sc(b_, .9984)))
    a = np.asarray(im, np.float32) / 255
    # ореол: из ярких мест, три размера (близкий, средний, широкий)
    hi = np.clip((a - .70) / .30, 0, 1) * a
    small = Image.fromarray((hi * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.BILINEAR)
    bl = 0
    for r, w in ((2, .55), (7, .35), (20, .30)):
        bl = bl + np.asarray(small.filter(ImageFilter.GaussianBlur(r)).resize((W, H), Image.BILINEAR), np.float32) / 255 * w
    a = 1 - (1 - a) * (1 - np.clip(bl * glow * 1.6, 0, 1))
    # S-кривая и сплит-тон
    a = a + .22 * (a * a * (3 - 2 * a) - a)
    lum = (a @ np.array([.2126, .7152, .0722], np.float32))[..., None]
    a = a + (1 - lum) * np.array([-.010, .002, .022], np.float32) * (1 - lum) + lum * lum * np.array([.026, .010, -.018], np.float32)
    a = a * _VIN
    # зерно: сильнее в средних тонах, рисунок свой на каждом кадре
    if _GRAIN is None:
        _GRAIN = np.random.default_rng(3).normal(0, 1, (H + 64, W + 64)).astype(np.float32)
    rng = np.random.default_rng(n + 11)
    oy, ox = rng.integers(0, 64, 2)
    gr = _GRAIN[oy:oy + H, ox:ox + W][..., None]
    a = a + gr * .010 * (1 - np.abs(lum * 2 - 1) * .6)   # сильнее — файл раздувается в разы
    return Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8))


_GRAIN = None


# ---------- склейки ----------
def perehod(im, s, flash=0.0):
    """Склейка «рывок зумом»: кадр уезжает вперёд с радиальным смазом. s 0..1 сила, flash 0..1 вспышка на самом стыке."""
    if s <= 0.01 and flash <= 0.01:
        return im
    acc = None
    for j in range(5):
        k = 1 + .10 * s + .035 * s * j
        w2, h2 = round(W * k), round(H * k)
        c = im.resize((w2, h2), Image.BILINEAR).crop(((w2 - W) // 2, (h2 - H) // 2, (w2 - W) // 2 + W, (h2 - H) // 2 + H))
        a = np.asarray(c, np.float32)
        acc = a if acc is None else acc + a
    a = acc / 5
    if flash > 0:
        a = a + (255 - a) * .45 * flash
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


# ---------- проверка кадра ----------
def zamer(im, titry, t=99.0, metki=None):
    """Замер кадра до титров: что не так. titry: объект Titles. t: секунда сцены. metki: что записал рендер (подписи, герои).
    Возвращает список предупреждений (пустой = чисто)."""
    a = np.asarray(im.convert('L').resize((W // 4, H // 4)), np.float32)
    bad = []
    m = a.mean()
    if m < 22:
        bad.append(f'тёмный кадр (средняя яркость {m:.0f} из 255)')
    if m > 200:
        bad.append(f'пересвет (средняя яркость {m:.0f})')
    white = (a > 250).mean()
    if white > .12:
        bad.append(f'выбито в белое {white * 100:.0f}% кадра')
    # под каждым словом отдельно: светлый фон и край предмета (облако, луч, крыша), который буква перечёркивает
    s = np.asarray(im.convert('L').resize((W // 4, H // 4)).filter(ImageFilter.GaussianBlur(1.2)), np.float32)
    gy, gx = np.gradient(s)
    kray = np.hypot(gx, gy)
    for w_, x0, y0, x1, y1, at in titry.boxes:
        if t < at:
            continue
        k = (slice(max(0, int(y0 / 4)), int(y1 / 4)), slice(max(0, int(x0 / 4)), int(x1 / 4)))
        if not a[k].size:
            continue
        if (a[k] > 185).mean() > .22:
            bad.append(f'под словом «{w_}» светлый фон: буквы потеряются')
        elif (kray[k] > 9).mean() > .05:
            bad.append(f'под словом «{w_}» край предмета: опусти предмет, сдвинь камеру или подними титры')
    bad += zamer_mest(titry, metki, t)
    if (kray > 9).mean() < .002:
        bad.append('кадр почти пустой: пусть предмет будет виден с первого кадра')
    low = a[int(H / 4 * .62):, :]
    if (low > 248).mean() > .025:
        bad.append(f'белое пятно внизу ({(low > 248).mean() * 100:.0f}% нижней части): отражение лампы в полу или жидкости, спрячь лампу из отражений (visible_glossy = False)')
    mid = a[int(H / 4 * .35):int(H / 4 * .8), int(W / 4 * .2):int(W / 4 * .8)]
    edge = np.concatenate([a[:, :int(W / 4 * .12)].ravel(), a[:, -int(W / 4 * .12):].ravel()])
    if mid.mean() < edge.mean() * .9:
        bad.append('центр не ярче краёв: герой не выделен светом')
    return bad


def zamer_mest(titry, metki, t):
    """Где на экране герои и подписи: обрезано краем, залезло под титры."""
    bad = []
    for g in (metki or {}).get('geroi', []):
        x0, y0, x1, y1 = g['x0'], g['y0'], g['x1'], g['y1']
        wd, hg = max(1, x1 - x0), max(1, y1 - y0)
        cut = max(-x0 / wd, (x1 - W) / wd, -y0 / hg, (y1 - H) / hg)
        if cut > .05:
            bad.append(f'«{g["name"]}» обрезан краем кадра на {cut * 100:.0f}%')
        over = [w_ for w_, a0, b0, a1, b1, at in titry.boxes if t >= at and min(x1, a1) - max(x0, a0) > 12 and min(y1, b1) - max(y0, b0) > 12]
        if over:
            bad.append(f'«{g["name"]}» залез под титры ({", ".join(over)})')
    for m in (metki or {}).get('metki', []):
        if not m['vidno']:
            bad.append(f'подпись «{m["text"]}» указывает за край кадра')
    return bad


def rezkost(im):
    """Резкость кадра (дисперсия лапласиана на уменьшенном сером кадре). Нужна, чтобы найти смазанные кадры внутри сцены."""
    a = np.asarray(im.convert('L').resize((W // 3, H // 3)), np.float32)
    lap = a[1:-1, 1:-1] * 4 - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]
    return float(lap.var())


# ---------- титры ----------
def word_img(text, size, color):
    f = font(size, 900)
    x0, y0, x1, y1 = f.getbbox(text)
    p = int(size * .45)
    im = Image.new('RGBA', (x1 - x0 + 2 * p, int(size * 1.3) + 2 * p), (0, 0, 0, 0))
    sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((p - x0, p + size * .06), text, font=f, fill=(0, 0, 0, 190))
    im = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(size * .11)), im)
    ImageDraw.Draw(im).text((p - x0, p), text, font=f, fill=(*color, 255))
    return im, x1 - x0, p


class Titles:
    """Слова выскакивают по одному. phrase = dict(lines=['ТООНУН', '*БАЛЫ'], y=230, size=120), * значит жёлтым."""

    def __init__(self, phrase, times):
        self.items, self.boxes = [], []
        size, y = phrase.get('size', 118), phrase.get('y', 230)

        def shirina(ws, sz):
            return sum(font(sz, 900).getlength(w.lstrip('*')) for w in ws) + sz * .3 * (len(ws) - 1)

        def vlezet(ws):
            sz = size
            while shirina(ws, sz) > W - 130 and sz > 30:
                sz *= .97
            return sz
        lines = [ln.split() for ln in phrase['lines']]
        # длинная строка не мельчает, а переносится, пока строк не больше трёх
        i = 0
        while i < len(lines):
            if len(lines) < 3 and len(lines[i]) > 1 and vlezet(lines[i]) < size * .85:
                ws = lines[i]
                k = min(range(1, len(ws)), key=lambda q: max(shirina(ws[:q], size), shirina(ws[q:], size)))
                lines[i:i + 1] = [ws[:k], ws[k:]]
            i += 1
        szs = [vlezet(ws) for ws in lines]
        szs = [min(s, min(szs) / .85) for s in szs]        # соседние строки не отличаются по росту больше чем на 15%
        k = 0
        for ws, sz in zip(lines, szs):
            gap = sz * .3
            x = (W - shirina(ws, sz)) / 2
            for w in ws:
                c, w = (YELLOW, w[1:]) if w.startswith('*') else ((255, 255, 255), w)
                im, ww, p = word_img(w, sz, c)
                t = times[min(k, len(times) - 1)]
                self.items.append((im, x + ww / 2, y + sz * .6, t))
                self.boxes.append((w, x, y + sz * .1, x + ww, y + sz * 1.05, t))
                x += font(sz, 900).getlength(w) + gap
                k += 1
            y += sz * 1.16
        self.niz = y

    def draw(self, fr, t):
        for im, cx, cy, at in self.items:
            q = t - at
            if q < 0:
                continue
            s = 1 + 0.35 * math.exp(-q * 16) * math.cos(q * 22) if q < .5 else 1.0
            a = min(1, q / .07)
            im2 = im if abs(s - 1) < .004 else im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.BICUBIC)
            if a < 1:
                im2 = im2.copy()
                im2.putalpha(im2.getchannel('A').point(lambda v: int(v * a)))
            fr.paste(im2, (int(cx - im2.width / 2), int(cy - im2.height / 2)), im2)


def risuy_metki(fr, metki, t, niz=0):
    """Подписи с выноской: точка на предмете, линия, плашка. Место точки посчитал рендер, поэтому подпись едет вместе с предметом,
    всегда читается и не вылезает за край и под титры."""
    for m in (metki or {}).get('metki', []):
        q = (t - m['t0']) / .28
        if q <= 0 or not m['vidno']:
            continue
        q = 1 - (1 - min(1, q)) ** 3
        sz = m.get('size', 58)
        f = font(sz, 900)
        x0, y0, x1, y1 = f.getbbox(m['text'])
        pw, ph = x1 - x0 + sz * 1.0, sz * 1.55
        cx = min(W - 40 - pw / 2, max(40 + pw / 2, m['x'] + m['dx']))
        cy = min(H - 330 - ph / 2, max(niz + 20 + ph / 2, m['y'] + m['dy']))   # низ экрана занимают кнопки Instagram
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        col = tuple(m.get('cvet', (255, 255, 255)))
        ex, ey = m['x'] + (cx - m['x']) * q, m['y'] + (cy - m['y']) * q
        d.line((m['x'], m['y'], ex, ey), fill=(*col, 235), width=6)
        d.ellipse((m['x'] - 15, m['y'] - 15, m['x'] + 15, m['y'] + 15), fill=(*col, 255), outline=(20, 20, 26, 255), width=5)
        if q > .55:
            k = (q - .55) / .45
            w2, h2 = pw / 2 * (.7 + .3 * k), ph / 2 * (.7 + .3 * k)
            d.rounded_rectangle((cx - w2, cy - h2, cx + w2, cy + h2), radius=h2 * .45, fill=(*col, int(255 * k)))
            dark = sum(col) > 380
            d.text((cx, cy), m['text'], font=font(sz * (.7 + .3 * k), 900), fill=(*((18, 18, 24) if dark else (255, 255, 255)), int(255 * k)), anchor='mm')
        fr.paste(ov, (0, 0), ov)


# ---------- голос ----------
def load_audio(path):
    r = subprocess.run([FFMPEG, '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'], capture_output=True)
    if r.returncode or not r.stdout:
        raise SystemExit(f'не открылся звук {path}: ' + r.stderr.decode()[-400:])
    return np.frombuffer(r.stdout, np.float32).copy()


def letters(w):
    return max(1, sum(ch.isalnum() for ch in w))


def align(voice, spoken, stamps=None):
    """Когда звучит каждое слово. spoken = ['Тоонун балы.', ...] (по фразам).
    stamps: json ElevenLabs with-timestamps, если есть. Без него: паузы ищем по громкости, внутри фразы раскладка по буквам."""
    words = [(i, w) for i, p in enumerate(spoken) for w in p.split() if any(c.isalnum() for c in w)]
    res = [[] for _ in spoken]
    if stamps:
        al = json.load(open(stamps))
        al = al.get('alignment', al)
        seq = [(s, e) for c, s, e in zip(al['characters'], al['character_start_times_seconds'], al['character_end_times_seconds']) if c.isalnum()]
        k = 0
        for i, w in words:
            n = letters(w)
            res[i].append((seq[min(k, len(seq) - 1)][0], seq[min(k + n - 1, len(seq) - 1)][1]))
            k += n
        return res
    hop = SR // 100
    e = np.array([np.sqrt(np.mean(voice[i:i + hop * 2] ** 2)) for i in range(0, len(voice) - hop, hop)])
    on = e > max(.004, e.max() * .06)
    idx = np.where(on)[0]
    a, b = idx[0], idx[-1]
    gaps, i = [], a
    while i < b:
        if not on[i]:
            j = i
            while not on[j]:
                j += 1
            gaps.append((j - i, i, j))
            i = j
        i += 1
    need = len(spoken) - 1
    total = sum(letters(w) for _, w in words)
    want, acc = [], 0
    for p in spoken[:-1]:
        acc += sum(letters(w) for w in p.split())
        want.append(a + (b - a) * acc / total)
    cuts = []
    for x in want:   # ближайшая к расчётному месту и самая длинная пауза
        best = max((g for g in gaps if g not in cuts), key=lambda g: g[0] - abs((g[1] + g[2]) / 2 - x) * .35, default=(0, int(x), int(x)))
        cuts.append(best)
    cuts.sort(key=lambda g: g[1])
    seg = [(a if i == 0 else cuts[i - 1][2], b if i == need else cuts[i][1]) for i in range(len(spoken))]
    for i, p in enumerate(spoken):
        ws = [w for w in p.split() if any(c.isalnum() for c in w)]
        n, t0, t1 = sum(map(letters, ws)), seg[i][0] / 100, seg[i][1] / 100
        k = 0
        for w in ws:
            res[i].append((t0 + (t1 - t0) * k / n, t0 + (t1 - t0) * (k + letters(w)) / n))
            k += letters(w)
    return res


# ---------- звук ----------
def _env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / d)


def _filt(x, f0, f1=None, hp=False):
    f1 = f1 or f0
    y, lo = np.zeros_like(x), 0.0
    c = 1 - np.exp(-2 * np.pi * np.linspace(f0, f1, len(x)) / SR)
    for i in range(len(x)):
        lo += c[i] * (x[i] - lo)
        y[i] = x[i] - lo if hp else lo
    return y


def sfx(name):
    r = np.random.default_rng(4)
    if name == 'whoosh':
        n = int(.5 * SR)
        s = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
        return _filt(r.normal(size=n) * s, 300, 5000) * .9
    if name == 'hit':
        n = int(.9 * SR)
        t = np.arange(n) / SR
        return np.sin(2 * np.pi * (48 * t + 5 * (1 - np.exp(-t * 22)))) * np.exp(-t * 6) + _filt(r.normal(size=n), 2500) * np.exp(-t * 40) * .8
    if name == 'splash':
        n = int(1.1 * SR)
        t = np.arange(n) / SR
        x = _filt(r.normal(size=n), 5200, 900) * (np.exp(-t * 4.5) * np.minimum(1, t / .01))
        for _ in range(26):
            k, f, m = r.integers(0, int(.75 * SR)), r.uniform(500, 1700), int(.07 * SR)
            q = np.arange(m) / SR
            x[k:k + m] += .16 * np.sin(2 * np.pi * (f * q + 2600 * q * q)) * np.exp(-q * 55)
        return x * 1.5
    if name == 'pop':
        n = int(.16 * SR)
        t = np.arange(n) / SR
        return np.sin(2 * np.pi * (420 * t + 1500 * t * t)) * np.exp(-t * 26)
    if name == 'shine':
        n = int(1.4 * SR)
        t = np.arange(n) / SR
        return sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) * (t > s) for f, d, s in ((2093, 4, 0), (2637, 4.5, .05), (3136, 5, .1), (4186, 6, .15))) * .25
    raise KeyError(name)


def komuz(f, dur, bright=.5):
    """Щипок струны (комуз): алгоритм Карплуса и Стронга."""
    n, p = int(dur * SR), int(SR / f)
    r = np.random.default_rng(int(f))
    buf = r.uniform(-1, 1, p)
    buf = bright * buf + (1 - bright) * np.convolve(buf, np.ones(5) / 5, 'same')
    o = np.zeros(n)
    for i in range(n):
        o[i] = buf[i % p]
        buf[i % p] = .4965 * (buf[i % p] + buf[(i + 1) % p])
    return o


def music(sec, bpm=112, seed=1):
    """Своя музыка: комуз, бочка, хлопок. Ничьих прав внутри нет."""
    n = int((sec + 1) * SR)
    m, st = np.zeros(n), 60 / bpm / 4
    base = 146.83
    scale = [0, 3, 5, 7, 10, 12, 15, 17]
    riff = [0, None, 3, 0, 4, None, 3, 2, 0, None, 3, 5, 4, 3, 2, None, 0, None, 3, 0, 5, None, 6, 5, 4, None, 3, 4, 2, 1, 0, None]
    cache = {}

    def put(x, at, g):
        i = int(at * SR)
        if i < n:
            k = min(len(x), n - i)
            m[i:i + k] += x[:k] * g
    t = np.arange(int(.32 * SR)) / SR
    kick = np.sin(2 * np.pi * (46 * t + 4.5 * (1 - np.exp(-t * 30)))) * np.exp(-t * 11)
    r = np.random.default_rng(seed)
    clap = _filt(r.normal(size=int(.2 * SR)), 900, hp=True) * np.exp(-np.arange(int(.2 * SR)) / SR * 24)
    hat = _filt(r.normal(size=int(.05 * SR)), 7000, hp=True) * np.exp(-np.arange(int(.05 * SR)) / SR * 90)
    i = 0
    while i * st < sec:
        at, q = i * st, i % 16
        if q in (0, 6, 8, 11):
            put(kick, at, .62)
        if q in (4, 12):
            put(clap, at, .30)
        if i % 2 == 0:
            put(hat, at, .13)
        d = riff[i % 32]
        if d is not None:
            for sh, g in ((0, .52), (-12, .26)):
                f = base * 2 ** ((scale[d] + sh + 12) / 12)
                if f not in cache:
                    cache[f] = komuz(f, .75)
                put(cache[f], at + .004 * (sh != 0), g)
        if q == 0:
            f = base / 2 * 2 ** ([0, 0, -2, 3][(i // 16) % 4] / 12)
            tt = np.arange(int(15 * st * SR)) / SR
            put(np.tanh(2 * np.sin(2 * np.pi * f * tt)) * np.exp(-tt * 1.4), at, .08)
        i += 1
    return m[:int(sec * SR)]


def soundtrack(path, sec, hits, voice=None, track=None, music_gain=None):
    """hits = [(сек, 'hit', громкость)]. voice: массив. track: своя музыка файлом, иначе своя синтезом."""
    n = int(sec * SR)
    mix = np.zeros(n)
    mu = load_audio(track) if track else music(sec)
    mu = np.resize(mu, n) / (np.abs(mu).max() + 1e-9)
    mu *= music_gain if music_gain is not None else (.20 if voice is not None else .55)
    fade = int(.7 * SR)
    mu[-fade:] *= np.linspace(1, 0, fade)
    mix += mu
    for at, name, g in hits:
        x = sfx(name)
        x = x / np.abs(x).max()
        i = max(0, int(at * SR))
        k = min(len(x), n - i)
        if k > 0:
            mix[i:i + k] += x[:k] * g
    if voice is not None:
        k = min(len(voice), n)
        mix[:k] += voice[:k] / (np.abs(voice).max() + 1e-9) * .9
    k = .17 / (np.sqrt(np.mean(mix ** 2)) + 1e-9)          # громкость как у роликов в ленте, пики мягко прижаты
    mix = np.tanh(mix * k)
    mix = mix / np.abs(mix).max() * .88
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype('<i2').tobytes())

"""Этикетки, экраны и надписи: рисуются кодом (Pillow), кыргызские буквы Ө Ү Ң на месте."""
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))


def font(size, weight=800):
    f = ImageFont.truetype(os.path.join(HERE, 'shrift', 'Montserrat-wght.ttf'), int(size))
    f.set_variation_by_axes([weight])
    return f


def fit(draw, text, width, size, weight=900):
    while size > 10 and draw.textlength(text, font=font(size, weight)) > width:
        size *= 0.95
    return font(size, weight)


def label(path, title, sub='', bg=(255, 249, 232), main=(120, 52, 4), accent=(216, 122, 10), size=(2400, 696), art=None, tw=.36):
    """Простая этикетка: полосы, рисунок сверху, крупное название, строка снизу. art(draw, w, h) рисует своё.
    size подобран под банку jar; для bottle бери (2460, 600), для can (2200, 890) и tw=.25. tw: доля ширины под название."""
    w, h = size
    im = Image.new('RGB', size, bg)
    d = ImageDraw.Draw(im)
    b = int(h * .07)
    d.rectangle((0, 0, w, b), fill=accent)
    d.rectangle((0, h - b, w, h), fill=accent)
    if art:
        art(d, w, h)
    yt, ys, kt, ks = (.66, .84, .26, .10) if art else (.45, .70, .34, .13)    # без рисунка название по центру и крупнее
    d.text((w / 2, h * yt), title, font=fit(d, title, w * tw, h * kt), fill=main, anchor='mm')
    if sub:
        d.text((w / 2, h * ys), sub, font=fit(d, sub, w * tw, h * ks, 700), fill=accent, anchor='mm')
    im.save(path)
    return path


def mountains(d, w, h):
    s = h / 900
    x = w / 2
    d.polygon([(x - 400 * s, 480 * s), (x - 230 * s, 250 * s), (x - 110 * s, 380 * s), (x, 140 * s), (x + 150 * s, 370 * s), (x + 240 * s, 270 * s), (x + 400 * s, 480 * s)], fill=(32, 92, 66))
    d.polygon([(x - 62 * s, 262 * s), (x, 140 * s), (x + 80 * s, 262 * s), (x + 36 * s, 238 * s), (x + 4 * s, 280 * s), (x - 30 * s, 240 * s)], fill=(255, 255, 255))

"""Мини-завод 3D-роликов. Одна команда = готовый вертикальный mp4 для Reels.

  python zavod.py roliki/bal.py kadry            картинка со всеми кадрами: проверить глазами (1-2 минуты)
  python zavod.py roliki/bal.py chernovik        быстрый черновик с движением и звуком
  python zavod.py roliki/bal.py gotovo           чистовик 1080x1920
  ... --golos golos.mp3 [--taimingi t.json]      сцены и слова сами встают под голос
  ... --muzyka track.mp3                         своя музыка вместо встроенной
  ... --scena 2                                  пересчитать только одну сцену (остальные берутся готовые)
  ... --minut 4                                  считать не дольше 4 минут и остановиться; та же команда продолжит с того же места
Кадры складываются в out/<ролик>/, прерванный рендер продолжается с того же места.
"""
import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
MODES = {'kadry': (450, 800, 14, 24), 'chernovik': (360, 640, 4, 12), 'gotovo': (720, 1280, 6, 24)}  # ширина, высота, лучи, кадров/с


def load(path):
    sp = importlib.util.spec_from_file_location('rolik', path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def plan(r, args):
    """Начало и длина каждой сцены, время каждого слова титров."""
    import montaj
    voice, durs, times = None, [s['sec'] for s in r.SCENES], None
    if args.golos:
        voice = montaj.load_audio(args.golos)
        al = montaj.align(voice, [s['golos'] for s in r.SCENES], args.taimingi)
        starts = [0.0] + [max(.1, a[0][0] - .12) for a in al[1:]]
        end = len(voice) / montaj.SR + getattr(r, 'TAIL', 1.6)
        durs = [b - a for a, b in zip(starts, starts[1:] + [end])]
        durs = [round(d * 24) / 24 for d in durs]
        times = [[w[0] - s for w in a] for s, a in zip(starts, al)]
    starts = [sum(durs[:i]) for i in range(len(durs))]
    ev = []
    for i, s in enumerate(r.SCENES):
        n = sum(len(x.split()) for x in s['titry']['lines'])
        if times and len(times[i]) == n:
            ev.append([max(0, t) for t in times[i]])
        else:
            a, step = s.get('t0', .25), s.get('step', .22)
            ev.append([a + k * step for k in range(n)])
    return voice, starts, durs, ev


def mesta(folder, f):
    """Где на экране подписи и герои этого кадра (рендер кладёт json рядом с png)."""
    p = os.path.join(folder, f[:-4] + '.json')
    return json.load(open(p)) if os.path.exists(p) else None


DOLI = (.03, .28, .52, .76, .98)   # какие моменты сцены показывать на листе: начало и конец обязательно


def frame_list(sec, mode):
    return range(0, round(sec * 24), 24 // MODES[mode][3])


def render_scene(r, i, dur, mode, folder, only=None, until=None):
    import scena
    w, h, spp, fps = MODES[mode]
    spp = r.SCENES[i].get('luchi', {}).get(mode, spp)
    scena.FPS = 24
    c = scena.Ctx(dur, w, h, spp)
    r.SCENES[i]['scena'](c)
    c.bake(blur=r.SCENES[i].get('smaz', False) and mode != 'chernovik')
    todo = only if only is not None else frame_list(dur, mode)
    t0 = time.time()
    for k, f in enumerate(todo):
        p = os.path.join(folder, f's{i}_{f:04d}.png')
        if until and time.time() > until:
            return
        if not (os.path.exists(p) and os.path.getsize(p) > 1000):
            c.render(f, p + '.tmp.png')
            os.replace(p + '.tmp.png', p)
            if k % 12 == 0:
                print(f'сцена {i + 1}: кадр {k + 1}/{len(todo)}, {(time.time() - t0) / (k + 1):.1f} с на кадр', flush=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('rolik')
    a.add_argument('mode', choices=list(MODES))
    a.add_argument('--golos')
    a.add_argument('--taimingi')
    a.add_argument('--muzyka')
    a.add_argument('--scena', type=int)
    a.add_argument('--minut', type=float)
    a.add_argument('--do', type=float, help='служебное: до какого времени считать')
    a.add_argument('--tolko', type=int, help='служебное: одна сцена в отдельном процессе')
    args = a.parse_args()
    r = load(args.rolik)
    name = os.path.splitext(os.path.basename(args.rolik))[0]
    outdir = os.path.join(os.getcwd(), 'out', name)
    folder = os.path.join(outdir, args.mode)
    os.makedirs(folder, exist_ok=True)
    voice, starts, durs, ev = plan(r, args)

    if args.tolko is not None:
        i = args.tolko
        n = round(durs[i] * 24)
        only = [int(n * q) for q in DOLI] if args.mode == 'kadry' else None
        return render_scene(r, i, durs[i], args.mode, folder, only, args.do)

    if args.mode == 'kadry':
        for f in os.listdir(folder):
            if args.scena is None or f.startswith(f's{args.scena - 1}_'):
                os.remove(os.path.join(folder, f))
    # длина сцены поменялась (другой голос) или просили пересчитать: старые кадры этой сцены не годятся
    mark = os.path.join(folder, 'dliny.txt')
    old = open(mark).read().split() if os.path.exists(mark) else []
    for i, d in enumerate(durs):
        if args.scena == i + 1 or (old and (i >= len(old) or old[i] != f'{d:.3f}')):
            for f in os.listdir(folder):
                if f.startswith(f's{i}_'):
                    os.remove(os.path.join(folder, f))
    open(mark, 'w').write(' '.join(f'{d:.3f}' for d in durs))
    # код сцены поправили: её старые кадры тоже не годятся, остальные сцены не трогаем
    if args.mode != 'kadry':
        import hashlib
        import inspect
        src = [inspect.getsource(s['scena']) for s in r.SCENES]
        obsh = open(args.rolik, encoding='utf-8').read().split('\nSCENES')[0] + '\n'
        for s in src:
            obsh = obsh.replace(s, '')
        otp = [hashlib.md5(s.encode()).hexdigest() for s in src + [obsh]]
        mark = os.path.join(folder, 'kod.txt')
        old = open(mark).read().split() if os.path.exists(mark) else []
        est = {f[:f.index('_')] for f in os.listdir(folder) if f.endswith('.png')}
        for i in range(len(src)):
            if f's{i}' in est and (i >= len(old) - 1 or old[i] != otp[i]) and old:
                print(f'сцена {i + 1} изменилась: считаю её заново', flush=True)
                for f in os.listdir(folder):
                    if f.startswith(f's{i}_'):
                        os.remove(os.path.join(folder, f))
        if old and est and old[-1] != otp[-1]:
            print('⚠ изменился общий код файла (вне сцен). Если он влияет на картинку, пересчитай нужную сцену: --scena N', flush=True)
        open(mark, 'w').write(' '.join(otp))

    base = [sys.executable, os.path.abspath(__file__), args.rolik, args.mode]
    for k in ('golos', 'taimingi'):
        if getattr(args, k):
            base += ['--' + k, getattr(args, k)]
    until = time.time() + args.minut * 60 if args.minut else None
    if until:
        base += ['--do', str(until)]
    left = lambda i: [f for f in frame_list(durs[i], args.mode) if not os.path.exists(os.path.join(folder, f's{i}_{f:04d}.png'))]
    for i in range(len(r.SCENES)):
        if args.mode != 'kadry' and not left(i):
            continue
        if until and time.time() > until:
            break
        p = subprocess.Popen(base + ['--tolko', str(i)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        log = []
        for ln in p.stdout:
            log.append(ln)
            if ln.startswith('сцена'):
                print(ln, end='', flush=True)
        if p.wait():
            raise SystemExit(f'сцена {i + 1} упала:\n' + ''.join(log[-25:]))

    if args.mode != 'kadry':
        n = sum(len(left(i)) for i in range(len(r.SCENES)))
        if n:
            print(f'пауза: осталось {n} кадров, запусти ту же команду ещё раз')
            return

    from PIL import Image
    import montaj
    tt = [montaj.Titles(s['titry'], e) for s, e in zip(r.SCENES, ev)]

    if args.mode == 'kadry':
        fs = sorted(os.listdir(folder))
        fs = [f for f in fs if f.endswith('.png')]
        cols, warn = len(DOLI), []
        sheet = Image.new('RGB', (cols * 405, math.ceil(len(fs) / cols) * 720))
        for k, f in enumerate(fs):
            i, n = int(f[1]), int(f[3:7])
            im = Image.open(os.path.join(folder, f)).convert('RGB').resize((montaj.W, montaj.H), Image.LANCZOS)
            ms = mesta(folder, f)
            for w_ in montaj.zamer(im, tt[i], n / 24, ms):
                warn.append(f'сцена {i + 1}, {n / 24:.1f} с: {w_}')
            im = montaj.grade(im, n)
            montaj.risuy_metki(im, ms, n / 24, tt[i].niz)
            tt[i].draw(im, n / 24)
            sheet.paste(im.resize((405, 720), Image.LANCZOS), ((k % cols) * 405, k // cols * 720))
        sheet.save(os.path.join(outdir, 'kadry.jpg'), quality=88)
        for w_ in warn:
            print('⚠', w_)
        print('замер кадров: чисто' if not warn else f'замер кадров: {len(warn)} ⚠ — посмотри эти кадры на листе и поправь сцену')
        print('готово:', os.path.join(outdir, 'kadry.jpg'))
        return

    fps = MODES[args.mode][3]
    total = sum(durs)
    hits = [(starts[i] + t, n, g) for i, s in enumerate(r.SCENES) for t, n, g in s.get('zvuki', [])]
    wav = os.path.join(outdir, 'zvuk.wav')
    montaj.soundtrack(wav, total, hits, voice, args.muzyka)
    dst = os.path.join(outdir, f'{name}-{args.mode}.mp4')
    enc = subprocess.Popen([montaj.FFMPEG, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{montaj.W}x{montaj.H}', '-r', str(fps), '-i', '-', '-i', wav,
                            '-vf', 'unsharp=5:5:0.45', '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', '-profile:v', 'high', 
                            '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:a', 'aac', '-b:a', '192k', '-ac', '2', '-shortest', '-movflags', '+faststart', dst], stdin=subprocess.PIPE)
    m = max(2, round(3 * fps / 24))                 # сколько кадров с каждой стороны стыка
    kind = getattr(r, 'PEREHOD', 'zoom')
    sharp, g, pred, stoit, v_doroge = [], 0, None, {}, {}
    for i in range(len(r.SCENES)):
        fl = list(frame_list(durs[i], args.mode))
        for k, f in enumerate(fl):
            im = Image.open(os.path.join(folder, f's{i}_{f:04d}.png')).convert('RGB').resize((montaj.W, montaj.H), Image.LANCZOS)
            sharp.append((i, k, len(fl), f, montaj.rezkost(im)))
            mal = np.asarray(im.convert('L').resize((135, 240)), np.float32)
            if k and pred is not None and np.abs(mal - pred).mean() < .16 * 24 / fps:
                stoit.setdefault(i, []).append(f)
            pred = mal
            if k % 3 == 0:                          # лист видит пять кадров сцены, здесь проверяется вся сцена
                for w_ in montaj.zamer(im, tt[i], f / 24, mesta(folder, f's{i}_{f:04d}.png')):
                    if 'под словом' in w_ or 'обрезан' in w_ or 'под титры' in w_ or 'пустой' in w_:
                        v_doroge.setdefault((i, re.sub(r' на \d+%', '', w_)), []).append(f / 24)
            im = montaj.grade(im, g)
            q = len(fl) - 1 - k
            s_out = (m - q) / m if i < len(r.SCENES) - 1 and q < m else 0
            s_in = (m - k) / m if i > 0 and k < m else 0
            if kind and (s_out or s_in):
                im = montaj.perehod(im, max(s_out, s_in) ** 1.5, .35 if (q == 0 and s_out) else .18 if (k == 0 and s_in) else 0)
            # титры и подписи после склейки: рывок смазывает картинку, а буквы остаются чёткими
            montaj.risuy_metki(im, mesta(folder, f's{i}_{f:04d}.png'), f / 24, tt[i].niz)
            tt[i].draw(im, f / 24)
            enc.stdin.write(im.tobytes())
            g += 1
    enc.stdin.close()
    if enc.wait():
        raise SystemExit('ffmpeg не собрал видео')
    for (i, w_), ts in v_doroge.items():
        print(f'⚠ сцена {i + 1}, {ts[0]:.1f}-{ts[-1]:.1f} с: {w_}')
    for i, fl in stoit.items():
        n = round(durs[i] * fps)
        if len(fl) > max(.35 * n, .6 * fps):
            print(f'⚠ СТОИТ: сцена {i + 1}, {len(fl) / fps:.1f} с почти без движения (с {fl[0] / 24:.1f} с): добавь наезд камеры или движение предмета')
    # смаз внутри сцены (не на стыке) — брак: зритель видит его сразу
    for i in range(len(r.SCENES)):
        sc_ = [x for x in sharp if x[0] == i]
        for j, (_, k, n, f, val) in enumerate(sc_):
            near = sorted(x[4] for x in sc_[max(0, j - 3):j] + sc_[j + 1:j + 4])
            med = near[len(near) // 2] if near else 0
            # смаз = кадр резко мутнее соседей (каша на один-два кадра); плавная смена сцены сюда не попадает
            if m <= k < n - m and med and val < med * .5 and not r.SCENES[i].get('smaz'):
                print(f'⚠ СМАЗ: сцена {i + 1}, {f / 24:.2f} с — резкость {val / med:.0%} от соседних кадров')
    mb = os.path.getsize(dst) / 1e6
    if mb > 28:   # чат Claude отдаёт файлы до 30 МБ: делаем лёгкую копию для телефона
        light = dst.replace('.mp4', '-telefon.mp4')
        kbit = int(26 * 8000 / total) - 200
        subprocess.run([montaj.FFMPEG, '-y', '-v', 'error', '-i', dst, '-c:v', 'libx264', '-b:v', f'{kbit}k', '-maxrate', f'{kbit}k', '-bufsize', f'{kbit * 2}k',
                        '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-movflags', '+faststart', light], check=True)
        print(f'лёгкая копия для телефона: {light}, {os.path.getsize(light) / 1e6:.1f} МБ')
    print(f'готово: {dst}, {total:.1f} с, {mb:.1f} МБ')


if __name__ == '__main__':
    main()

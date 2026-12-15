"""🧪 Склейка ролика (и «свой микс» — части разными стилями). Её же запускает song-reel.yml (задание video) — проверяется локально.
  python3 mix.py stitch <папка кадров> <выход.mp4> <draft: true|false> [T]
      кадры fr/00000.jpg… (с 4 машин, у микса — каждая часть своим стилем, переходы уже на кадрах — rec.js + styles/mixfx.js)
      → проверка: номера подряд с 0, без дыр (иначе ffmpeg молча обрежет ролик); если дан T и кадров не T·fps — предупреждение
      → черновик: 30 к/с, crf 26; чистовик: encode.sh (120 к/с → 30, размытие в движении).
  python3 mix.py local <папка стилей> <song.js-задание.json> <выход.mp4> [fps=30]
      локальный черновик целиком: song.py payload → rec.js (MIX, если микс) → stitch. Нужен Playwright (NODE_PATH)."""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def frames(d):
    """Номера кадров в папке → отсортированный список; дыра или не с нуля — ValueError"""
    ns = sorted(int(m.group(1)) for f in os.listdir(d) if (m := re.fullmatch(r'(\d{5})\.jpg', f)))
    if not ns:
        raise ValueError('нет кадров в ' + d)
    if ns[0] != 0 or ns[-1] != len(ns) - 1:
        miss = sorted(set(range(ns[-1] + 1)) - set(ns))[:5]
        raise ValueError(f'кадры не подряд: {len(ns)} шт., последний {ns[-1]}, нет {miss}')
    return ns


def stitch(d, out, draft, T=0.0):
    ff = os.path.join(d, 'fps.txt')   # rec.js пишет, если чистовик снят не 120 к/с (🧊 WebGL-стиль — 60)
    fps = 30 if draft else (int(open(ff).read().strip() or 120) if os.path.isfile(ff) else 120)
    fps = fps if fps in (30, 60, 120) else 120
    ns = frames(d)
    if T and abs(len(ns) - round(T * fps)) > 1:   # не роняем ролик — только предупреждение в журнале
        print(f'::warning::кадров {len(ns)}, а ждали {round(T * fps)} ({T} с × {fps})')
    if draft:
        cmd = ['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', os.path.join(d, '%05d.jpg'), '-c:v', 'libx264', '-preset', 'veryfast',
               '-pix_fmt', 'yuv420p', '-crf', '26', '-an', '-movflags', '+faststart', out]
    else:
        cmd = ['bash', os.path.join(HERE, 'encode.sh'), d, out, str(fps)]
    subprocess.run(cmd, check=True)
    print(f'склеено: {len(ns)} кадров ({fps} к/с) → {out}')


def local(styles, payload, out, fps=30):
    styles = os.path.abspath(styles)
    subprocess.run([sys.executable, os.path.join(HERE, 'song.py'), 'payload', open(payload, encoding='utf-8').read(), os.path.join(styles, 'song.js')], check=True)
    mp = os.path.join(styles, 'mix.json')
    song = json.loads(open(os.path.join(styles, 'song.js'), encoding='utf-8').read().split('=', 1)[1].split(';\n')[0])
    env = dict(os.environ, FR='fr_mix', T=str(song['dur']), DSF='0.75')
    if os.path.isfile(mp):
        env['MIX'] = mp
    else:
        env.setdefault('SCENE', json.load(open(payload, encoding='utf-8')).get('style', '1-neon-kod.html'))
    fr = os.path.join(styles, 'fr_mix')
    subprocess.run(['rm', '-rf', fr])
    subprocess.run(['node', os.path.join(HERE, 'rec.js'), styles, str(fps)], check=True, env=env)
    stitch(fr, out, True, song['dur'])


if __name__ == '__main__':
    a = sys.argv
    try:
        if a[1] == 'stitch':
            stitch(a[2], a[3], a[4] == 'true', float(a[5]) if len(a) > 5 and a[5] else 0.0)
        elif a[1] == 'check':
            print(len(frames(a[2])), 'кадров подряд')
        elif a[1] == 'local':
            local(a[2], a[3], a[4], int(a[5]) if len(a) > 5 else 30)
        else:
            raise SystemExit(__doc__)
    except ValueError as e:
        print('::error::' + str(e))
        sys.exit(1)

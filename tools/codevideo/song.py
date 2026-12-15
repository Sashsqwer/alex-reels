"""🎵 Песня → song.js для стилей.
  python3 song.py search "<название песни>"                 — найти в LRCLIB (строки с таймингами)
  python3 song.py make <id> <с какой строки> <сек> out.js — кусок песни в song.js
  python3 song.py payload '<json>' out.js [mix.json]    — из задания бота: {title, artist, lines:[[t,text],...], dur, opts, mix}
  mix — 🧪 свой микс {segs:[{a, f, o, tr}]}: план частей пишется в mix.json рядом с out.js (для rec.js MIX=…).
  opts — 🎛 настройки стиля из студии {seed, fx, pal, cam, pace, …} (common.js: U.OPT); нет — стиль как раньше.
Тайминги в song.js — от начала ролика (первая строка в 0.25 с)."""
import json, os, re, sys, urllib.parse, urllib.request

API = 'https://lrclib.net/api'
UA = {'User-Agent': 'alex-bots codevideo (github.com/sashsqwer/alex-bots)'}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        return json.loads(r.read().decode('utf-8'))


def parse_lrc(text):
    out = []
    for ln in (text or '').splitlines():
        m = re.match(r'\[(\d+):(\d+(?:\.\d+)?)\](.*)', ln.strip())
        if m:
            t = int(m.group(1)) * 60 + float(m.group(2))
            s = m.group(3).strip()
            if s:
                out.append([round(t, 2), s])
    return out


def fragment(lines, start, sec=24.0, lead=0.25):
    """Кусок с start-й строки длиной до sec секунд → [{t,e,text}] от начала ролика"""
    if not lines:
        return [], 0
    t0 = lines[start][0] - lead
    res = []
    for i in range(start, len(lines)):
        t, s = lines[i]
        if t - t0 > sec - 1.2:
            break
        nxt = lines[i + 1][0] if i + 1 < len(lines) else t + 3
        res.append({'t': round(t - t0, 2), 'e': round(min(nxt, t + 4.5) - t0 - 0.12, 2), 'text': s})
    dur = round(min(sec, res[-1]['e'] + 1.8), 2) if res else sec
    return res, dur


WORD = r'[a-z0-9_-]{1,16}'
FILE = r'(?:\d{1,2}-[a-z0-9-]+|u\d{3,12}(?:-video|-foto)?)\.html'
TRS = ('cut', 'flash', 'glitch', 'fade')


def clean_opts(o):
    """🎛 Настройки стиля: короткие ключи a-z, значения — короткие слова/числа (бот уже проверил, здесь — на всякий случай).
    🧪 свой микс эффектов: fxs — список эффектов, fxl — {строка: [эффект, слово]}"""
    if not isinstance(o, dict):
        return {}
    res = {}
    for k, v in list(o.items())[:20]:
        if not re.fullmatch(r'[a-z]{1,8}', str(k)):
            continue
        if k == 'fxs' and isinstance(v, list):
            v = [x for x in v[:20] if isinstance(x, str) and re.fullmatch(WORD, x)]
            if v:
                res[k] = v
            continue
        if k == 'fxl' and isinstance(v, list):   # PHP json_encode делает из {"0":…, "1":…} список — номер строки = место в списке
            v = {str(i): x for i, x in enumerate(v) if x is not None}
        if k == 'fxl' and isinstance(v, dict):
            d = {}
            for i, x in list(v.items())[:40]:
                if re.fullmatch(r'\d{1,2}', str(i)) and isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and re.fullmatch(WORD, x[0]) \
                        and isinstance(x[1], int) and not isinstance(x[1], bool) and -1 <= x[1] < 40:
                    d[str(i)] = [x[0], x[1]]
            if d:
                res[k] = d
            continue
        if isinstance(v, bool):
            v = 1 if v else 0
        if isinstance(v, (int, float)) and 0 <= v < 2 ** 31:
            res[k] = int(v)
        elif isinstance(v, str) and re.fullmatch(r'[a-z0-9_-]{1,16}', v):
            res[k] = v
    return res


def clean_mix(m, n):
    """🧪 Свой микс — части ролика разными стилями: {segs:[{a: первая строка, f: файл стиля, o: настройки, tr: переход}]} (бот уже проверил).
    Нужно 2…8 частей, первая — с 0-й строки, начала строго растут и меньше числа строк. Плохо — None (ролик одним стилем)."""
    segs = m.get('segs') if isinstance(m, dict) else None
    if not isinstance(segs, list) or not 2 <= len(segs) <= 8:
        return None
    out, prev = [], -1
    for k, x in enumerate(segs):
        if not isinstance(x, dict):
            return None
        a, f = x.get('a'), x.get('f')
        if not isinstance(a, int) or isinstance(a, bool) or a <= prev or a >= n or (k == 0 and a != 0) \
                or not isinstance(f, str) or not re.fullmatch(FILE, f):
            return None
        out.append({'a': a, 'f': f, 'o': clean_opts(x.get('o')), 'tr': x.get('tr') if x.get('tr') in TRS else 'cut'})
        prev = a
    return {'segs': out}


def mix_plan(song, mix):
    """План для rec.js (MIX=mix.json): части по времени, у каждой свой стиль и #o={настройки}, стыки с переходами.
    Стык — чуть раньше первой строки части: max(начало прошлой строки + 0.3, начало строки − 0.2) (как styles/mixfx.js cutsOf)."""
    L, segs, cuts, plan = song['lines'], mix['segs'], [], []
    for k, s in enumerate(segs):
        fr = 0.0 if k == 0 else round(max(L[s['a'] - 1]['t'] + 0.3, L[s['a']]['t'] - 0.2), 2)
        if k:
            cuts.append({'b': fr, 'tr': s['tr']})
        hs = '#o=' + urllib.parse.quote(json.dumps(s['o'], ensure_ascii=False, separators=(',', ':'))) if s['o'] else ''
        plan.append({'scene': s['f'], 'hash': hs, 'from': fr})
    for k, p in enumerate(plan):
        p['to'] = plan[k + 1]['from'] if k + 1 < len(plan) else song['dur']
    return {'dur': song['dur'], 'segs': plan, 'cuts': cuts}


# 🧪 у каждой части микса свои настройки — в адресе кадра (#o=…), как в превью студии (miniapp-build.sh)
HASH_OPTS = 'try{var m=location.hash.match(/[#&]o=([^&]*)/);if(m)window.SONG.opts=JSON.parse(decodeURIComponent(m[1]))}catch(e){}\n'


def write_js(song, out, hash_opts=False):
    with open(out, 'w', encoding='utf-8') as f:
        f.write('window.SONG=' + json.dumps(song, ensure_ascii=False) + ';\n' + (HASH_OPTS if hash_opts else ''))


def main():
    cmd = sys.argv[1]
    if cmd == 'search':
        for x in get(API + '/search?q=' + urllib.parse.quote(sys.argv[2]))[:8]:
            print(x['id'], '|', x['artistName'], '—', x['trackName'], '|', int(x.get('duration') or 0), 'с |', 'тайминги' if x.get('syncedLyrics') else 'без таймингов')
    elif cmd == 'make':
        x = get(API + '/get/' + sys.argv[2])
        lines = parse_lrc(x.get('syncedLyrics'))
        fr, dur = fragment(lines, int(sys.argv[3]), float(sys.argv[4]))
        write_js({'title': x['trackName'], 'artist': x['artistName'], 'dur': dur, 'lines': fr}, sys.argv[5])
        print(len(fr), 'строк,', dur, 'с')
    elif cmd == 'payload':
        p = json.loads(sys.argv[2])
        lines = p.get('lines') or []
        if lines and isinstance(lines[0], list):   # [[t,text],...] абсолютные секунды песни
            fr, dur = fragment([[float(a), str(b)] for a, b in lines], 0, float(p.get('dur') or 24))
        else:
            fr, dur = lines, float(p.get('dur') or 24)
        song = {'title': p.get('title', ''), 'artist': p.get('artist', ''), 'dur': dur, 'lines': fr}
        w = ' '.join(re.sub(r'[^a-z0-9 \-]', ' ', str(p.get('world') or '').lower()).split())[:80]   # 🎞 мотив песни для фона (pixabay.py pick)
        if w:
            song['world'] = w
        tx = ' '.join(re.sub(r'[^a-z0-9 \-]', ' ', str(p.get('texture') or '').lower()).split())[:60]   # 🪵 фактура поверхности под текстом
        if tx:
            song['texture'] = tx
        bp = p.get('bgpick')   # 🖼 фото фона, выбранное в студии (сервер уже проверил; здесь — только известные поля)
        if isinstance(bp, dict) and bp.get('src') in ('unsplash', 'tg'):
            song['bgpick'] = {k: str(bp[k])[:600] for k in ('src', 'id', 'url', 'by', 'f') if k in bp}
        opts = clean_opts(p.get('opts'))
        mix = clean_mix(p.get('mix'), len(fr))
        if opts and not mix:
            song['opts'] = opts
        write_js(song, sys.argv[3], bool(mix))
        mp = sys.argv[4] if len(sys.argv) > 4 else os.path.join(os.path.dirname(os.path.abspath(sys.argv[3])), 'mix.json')
        if mix:
            with open(mp, 'w', encoding='utf-8') as f:
                json.dump(mix_plan(song, mix), f, ensure_ascii=False)
        elif os.path.isfile(mp) and len(sys.argv) <= 4:
            os.remove(mp)   # старый план микса не должен попасть в обычный ролик
        print(len(fr), 'строк,', dur, 'с', ('· настройки ' + json.dumps(opts, ensure_ascii=False)) if opts and not mix else '',
              ('· 🧪 микс: ' + ' → '.join(x['f'] for x in mix['segs'])) if mix else '')


if __name__ == '__main__':
    main()

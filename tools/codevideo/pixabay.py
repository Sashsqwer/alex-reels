#!/usr/bin/env python3
"""🎞 Клипы и фото Pixabay под строки песни (song-reel.yml; ключ — секрет PIXABAY_API_KEY → env PIXABAY_KEY).
  python3 pixabay.py pick  styles/song.js pick.json [--photos]  — найти видео (и фото) под каждую строку → список (одна машина, чтобы все 4 рендерили одно и то же)
  python3 pixabay.py fetch pick.json styles                     — скачать, нарезать кадры clips/pNN/%04d.jpg (30 к/с, 720×1280), фото clips/pimg/NN.jpg,
                                                                  дописать в styles/song.js window.CLIPS_PX / window.PHOTOS_PX (их читает clips.js)
  python3 pixabay.py selftest                                   — проверка подбора без сети
Нет ключа или ничего не нашлось — пустой список: стили берут набор Mixkit (clips-shots.txt). Ответы API кэшируются на сутки (~/.cache/pixabay, правило Pixabay),
видео — по id. Ключ в журнал не пишем (адреса с ключом не печатаем)."""
import hashlib, json, os, random, re, subprocess, sys, time, urllib.parse, urllib.request

API_V = 'https://pixabay.com/api/videos/'
API_I = 'https://pixabay.com/api/'
CACHE = os.path.expanduser(os.environ.get('PIXABAY_CACHE', '~/.cache/pixabay'))
DAY = 86400
MAX_MB = 40
CLIP_SEC = 5.0   # длиннее — реже «туда-обратно» (clipFrame), видео живее
STOP = set('''и в во на не что как я ты он она мы вы они мне меня тебя тебе себя его её ее их это эти этот та тот то же ли бы но а да нет или уже ещё еще
так там тут где когда кто чем чтобы если ведь вот всё все всех был была были будет есть мой моя мои твой твоя твои наш свой со из за по под над от до для
у о об при про без через между ну ох ах эй oh yeah baby the a an and or of to in on is are i you me my your we it be do no not so up all that this with for
just like get got go dont im its'''.split())


def say(*a):
    print('Pixabay:', *a, flush=True)


def http_get(url: str, headers: dict | None = None, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers=dict({'User-Agent': 'alex-bots codevideo'}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def api(base: str, params: dict, key: str, get=http_get) -> dict:
    """Запрос к API с кэшем на сутки (ключ в имени файла кэша не участвует)"""
    os.makedirs(CACHE, exist_ok=True)
    tag = hashlib.sha256((base + json.dumps(params, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:24]
    f = os.path.join(CACHE, 'q-' + tag + '.json')
    if os.path.exists(f) and time.time() - os.path.getmtime(f) < DAY:
        try:
            return json.load(open(f, encoding='utf-8'))
        except ValueError:
            pass
    try:
        d = json.loads(get(base + '?' + urllib.parse.urlencode(dict(params, key=key))).decode('utf-8'))
    except Exception as e:   # без адреса: в нём ключ
        say('запрос не прошёл:', type(e).__name__, getattr(e, 'code', ''))
        return {}
    json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False)
    return d


def words(text: str) -> list:
    t = re.sub(r'\([^)]*\)', ' ', str(text).lower())
    ws = [w for w in re.split(r'[^\wёЁ]+', t) if len(w) >= 3 and w not in STOP and not w.isdigit()]
    uniq = list(dict.fromkeys(ws))
    top = sorted(uniq, key=lambda w: -len(w))   # самые длинные слова — самые «смысловые»
    return sorted(top[:2], key=uniq.index) + top[2:]   # первые два — в порядке строки (для запроса), дальше — по длине


def rendition(hit: dict) -> dict | None:
    """Самый лёгкий вариант, где короткая сторона ≥ 720 (кадр 720×1280), не больше 40 МБ; иначе самый крупный из лёгких"""
    vs = [v for v in (hit.get('videos') or {}).values() if isinstance(v, dict) and str(v.get('url', '')).startswith('https://') and v.get('width') and v.get('height')]
    vs = [v for v in vs if (v.get('size') or 0) <= MAX_MB * 1024 * 1024]
    if not vs:
        return None
    good = sorted([v for v in vs if min(v['width'], v['height']) >= 720], key=lambda v: v['width'] * v['height'])
    return good[0] if good else max(vs, key=lambda v: v['width'] * v['height'])


def pick_video(hits: list, used: set, rnd=None) -> tuple | None:
    """rnd — 🎲 вариант: случайная добавка к оценке, чтобы брать не всегда первый из выдачи"""
    best, bs = None, -1.0
    for k, h in enumerate(hits):
        if h.get('id') in used:
            continue
        v = rendition(h)
        if not v:
            continue
        s = (3 if v['height'] > v['width'] else 0) + (1 if (h.get('duration') or 0) >= CLIP_SEC + 0.5 else 0) - k * 0.1   # вертикальное, не короче плана, выше в выдаче
        if rnd:
            s += rnd.random() * 2.5 + k * 0.1   # 🎲: любой подходящий из выдачи, вертикальное всё равно важнее
        if s > bs:
            best, bs = (h, v), s
    return best


API_US = 'https://api.unsplash.com/search/photos'
API_PXP = 'https://api.pexels.com/v1/search'
API_PXV = 'https://api.pexels.com/videos/search'
API_OV = 'https://api.openverse.org/v1/images/'   # Openverse: без ключа, только CC0 и общественное достояние
# 📷 фон по умолчанию у стилей, где он выбирается (настройка bg): mix — строки по очереди фото/видео; остальные стили — видео
BG_DEF = {'19-glubina-video.html': 'tex', '20-obyom-video.html': 'tex'}   # tex — фактура: текст «написан» по фото поверхности; one — одно фото под мотив песни на весь ролик


def api_h(base: str, params: dict, auth: str, get=http_get) -> dict:
    """Unsplash / Pexels: ключ в заголовке Authorization (в кэш и журнал не попадает)"""
    os.makedirs(CACHE, exist_ok=True)
    tag = hashlib.sha256((base + json.dumps(params, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:24]
    f = os.path.join(CACHE, 'h-' + tag + '.json')
    if os.path.exists(f) and time.time() - os.path.getmtime(f) < DAY:
        try:
            return json.load(open(f, encoding='utf-8'))
        except ValueError:
            pass
    try:
        d = json.loads(get(base + '?' + urllib.parse.urlencode(params), {'Authorization': auth} if auth else {}).decode('utf-8'))
    except Exception as e:
        say('запрос не прошёл:', type(e).__name__, getattr(e, 'code', ''))
        return {}
    json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False)
    return d


def _first(items: list, used: set, rnd=None):
    items = [x for x in items if x[0] not in used]
    if not items:
        return None
    return items[int(rnd.random() * min(4, len(items)))] if rnd else items[0]


def unsplash_photo(q, used, key, get, rnd=None):
    d = api_h(API_US, {'query': q, 'orientation': 'portrait', 'per_page': 12, 'content_filter': 'high'}, 'Client-ID ' + key, get)
    it = [(('us', h.get('id')), h) for h in d.get('results') or [] if str((h.get('urls') or {}).get('regular', '')).startswith('https://')]
    got = _first(it, used, rnd)
    if not got:
        return None
    h = got[1]
    dl = str((h.get('links') or {}).get('download_location', ''))
    if dl.startswith('https://api.unsplash.com/'):   # правило Unsplash API: отметить скачивание
        try:
            get(dl, {'Authorization': 'Client-ID ' + key})
        except Exception:
            pass
    u = h['urls']['regular']
    return got[0], {'kind': 'photo', 'src': 'unsplash', 'url': u + ('&' if '?' in u else '?') + 'w=1080&fm=jpg&q=85', 'by': str((h.get('user') or {}).get('name', ''))[:60]}


# 🪵 «как у автора»: фактура тёплая рыже-коричневая, тёмная, контрастная, с бороздами (в исходном фото — вертикальными:
# стиль 19 «Макро» поворачивает фото на 90°, и борозды ложатся вдоль строк). Цифры сняты с кадров роликов-образцов (Lab, 0–100).
LOOK_TEX = {'L': 27.0, 'a': 7.7, 'b': 6.5, 'sd': 13.6, 'ori': 1.6}


def tex_stats(data: bytes) -> dict | None:
    """яркость, цвет (Lab), контраст и направление борозд по миниатюре; нет Pillow или битая картинка — None"""
    try:
        from PIL import Image
        import io, math
        im = Image.open(io.BytesIO(data)).convert('RGB')
        w, h = im.size; k = min(w, h)
        im = im.crop(((w - k) // 2, (h - k) // 2, (w + k) // 2, (h + k) // 2)).resize((96, 96))
        px = list(im.getdata())
    except Exception:
        return None
    def lin(c):
        c /= 255
        return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
    def f(t):
        return t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116
    Ls, As, Bs, Y = [], [], [], []
    for r, g, b in px:
        r, g, b = lin(r), lin(g), lin(b)
        x = (r * .4124 + g * .3576 + b * .1805) / .95047; y = r * .2126 + g * .7152 + b * .0722; z = (r * .0193 + g * .1192 + b * .9505) / 1.08883
        fx, fy, fz = f(x), f(y), f(z)
        Ls.append(116 * fy - 16); As.append(500 * (fx - fy)); Bs.append(200 * (fy - fz)); Y.append(116 * fy - 16)
    n = len(Ls); mL = sum(Ls) / n
    sd = (sum((v - mL) ** 2 for v in Ls) / n) ** .5
    gx = gy = 0.0
    for j in range(1, 95):
        for i in range(1, 95):
            gx += abs(Y[j * 96 + i + 1] - Y[j * 96 + i - 1]); gy += abs(Y[(j + 1) * 96 + i] - Y[(j - 1) * 96 + i])
    return {'L': mL, 'a': sum(As) / n, 'b': sum(Bs) / n, 'sd': sd, 'ori': gx / max(gy, 1e-6)}


def tex_score(st: dict, warm: bool = True) -> float:
    """чем меньше, тем ближе к фактуре образцов"""
    import math
    T = LOOK_TEX
    sc = abs(st['sd'] - T['sd']) / 4 + abs(math.log(max(st['ori'], .05) / T['ori'])) * 2.5
    if warm:
        sc += abs(st['L'] - T['L']) / 6 + abs(st['a'] - T['a']) / 3 + abs(st['b'] - T['b']) / 3
    return sc


def unsplash_tex(qs: list, used: set, key: str, get, rnd=None, warm: bool = True):
    """🪵 фактура «как у автора»: кандидаты Unsplash по нескольким запросам → миниатюры → оценка tex_score → лучшая (из 2 лучших — случайно)"""
    cand, seen = [], set()
    for q in qs:
        d = api_h(API_US, {'query': q, 'orientation': 'portrait', 'per_page': 12, 'content_filter': 'high'}, 'Client-ID ' + key, get)
        for h in d.get('results') or []:
            hid = h.get('id'); th = str((h.get('urls') or {}).get('small', ''))
            if not hid or hid in seen or ('us', hid) in used or not th.startswith('https://') or not str((h.get('urls') or {}).get('regular', '')).startswith('https://'):
                continue
            seen.add(hid); cand.append((q, h, th))
    scored = []
    for q, h, th in cand[:30]:
        try:
            st = tex_stats(get(th))
        except Exception:
            st = None
        if st:
            scored.append((tex_score(st, warm), q, h, st))
    if not scored:
        return None
    scored.sort(key=lambda x: x[0])
    sc, q, h, st = scored[int(rnd.random() * min(2, len(scored)))] if rnd else scored[0]
    say(f'фактура: {len(scored)} кандидатов, лучшая {h.get("id")} (оценка {sc:.2f}, L {st["L"]:.0f} a {st["a"]:.0f} b {st["b"]:.0f} контраст {st["sd"]:.0f} борозды {st["ori"]:.2f})')
    dl = str((h.get('links') or {}).get('download_location', ''))
    if dl.startswith('https://api.unsplash.com/'):
        try:
            get(dl, {'Authorization': 'Client-ID ' + key})
        except Exception:
            pass
    u = h['urls']['regular']
    return ('us', h.get('id')), {'kind': 'photo', 'src': 'unsplash', 'url': u + ('&' if '?' in u else '?') + 'w=1080&fm=jpg&q=85', 'by': str((h.get('user') or {}).get('name', ''))[:60], 'q': q}


def pexels_photo(q, used, key, get, rnd=None):
    d = api_h(API_PXP, {'query': q, 'orientation': 'portrait', 'per_page': 12}, key, get)
    it = [(('pp', h.get('id')), h) for h in d.get('photos') or [] if str((h.get('src') or {}).get('large2x', '')).startswith('https://')]
    got = _first(it, used, rnd)
    return (got[0], {'kind': 'photo', 'src': 'pexels', 'url': got[1]['src']['large2x'], 'by': str(got[1].get('photographer', ''))[:60]}) if got else None


def openverse_photo(q, used, get, rnd=None):
    d = api_h(API_OV, {'q': q, 'license': 'cc0,pdm', 'aspect_ratio': 'tall', 'size': 'large', 'mature': 'false', 'page_size': 20}, '', get)
    it = [(('ov', h.get('id')), h) for h in d.get('results') or [] if str(h.get('url', '')).startswith('https://') and (h.get('height') or 0) >= 1100
          and str(h.get('license', '')).lower() in ('cc0', 'pdm') and str(h.get('filetype') or 'jpg').lower() in ('jpg', 'jpeg', 'png')]
    got = _first(it, used, rnd)
    return (got[0], {'kind': 'photo', 'src': 'openverse', 'url': got[1]['url'], 'by': str(got[1].get('creator') or '')[:60]}) if got else None


def pexels_video(q, used, key, get, rnd=None):
    d = api_h(API_PXV, {'query': q, 'orientation': 'portrait', 'per_page': 12}, key, get)
    it = []
    for h in d.get('videos') or []:
        fs = [f for f in h.get('video_files') or [] if str(f.get('link', '')).startswith('https://') and f.get('width') and f.get('height') and str(f.get('file_type', '')).endswith('mp4')]
        good = sorted([f for f in fs if min(f['width'], f['height']) >= 720], key=lambda f: f['width'] * f['height'])
        if good and (h.get('duration') or 0) >= 3.5:
            it.append((('pv', h.get('id')), (h, good[0])))
    got = _first(it, used, rnd)
    if not got:
        return None
    h, f = got[1]
    return got[0], {'kind': 'video', 'src': 'pexels', 'url': f['link'], 'w': f['width'], 'h': f['height'], 'dur': h.get('duration') or 0, 'by': str((h.get('user') or {}).get('name', ''))[:60]}


def pixabay_video(q, lang, used, key, get, rnd=None):
    prm = {'q': q[:100], 'lang': lang, 'safesearch': 'true', 'per_page': 12, 'order': 'popular'}
    if rnd:
        prm.update(per_page=30, order=rnd.choice(['popular', 'latest']))
    p = pick_video(api(API_V, prm, key, get).get('hits') or [], {u[1] for u in used if u[0] == 'xv'}, rnd)
    if not p:
        return None
    h, v = p
    return ('xv', h['id']), {'kind': 'video', 'src': 'pixabay', 'url': v['url'], 'w': v['width'], 'h': v['height'], 'dur': h.get('duration') or 0, 'by': str(h.get('user', ''))[:60]}


def U_text(l) -> bool:
    return bool(words(l.get('text', '')))


def line_kind(mode: str, i: int) -> str:
    return 'photo' if mode == 'photo' or (mode == 'mix' and i % 2 == 0) else 'video'


def pick(song: dict, key: str, photos: bool = False, get=http_get, keys: dict | None = None, style: str = '') -> dict:
    """Под каждую строку — фон: 📷 фото (Unsplash → Openverse → Pexels) или 🎞 видео (Pexels → Pixabay); не нашлось одного — пробуем другое.
    Режим — настройка bg стиля (photo / video / mix), по умолчанию BG_DEF[стиль] или video. photos — ещё фото для фото-стилей (PHOTOS_PX, как раньше)."""
    keys = keys or {}
    us, pk = (keys.get('unsplash') or '').strip(), (keys.get('pexels') or '').strip()
    out = {'clips': [], 'photos': []}
    if not (key or us or pk) and not song.get('bgpick') and not any(isinstance(l, dict) and l.get('bk') for l in song.get('lines') or []):
        say('нет ключей Pixabay / Unsplash / Pexels — клипы Mixkit')
        return out
    opts = song.get('opts') if isinstance(song.get('opts'), dict) else {}
    mode = str(opts.get('bg') or BG_DEF.get(style, 'video'))
    mode = mode if mode in ('photo', 'video', 'mix', 'one', 'tex') else 'video'
    used, used_i = set(), set()
    # 🎲 вариант (seed в настройках заказа или у частей микса) — другие клипы: выдача шире, порядок «популярные»/«новые», выбор не первый
    seed = song_seed(song)
    rnd = random.Random(seed) if seed else None
    world = ' '.join(re.sub(r'[^a-z0-9 \-]', ' ', str(song.get('world') or '').lower()).split())
    bp = song.get('bgpick') if isinstance(song.get('bgpick'), dict) else None   # 🖼 фото выбрано в студии — весь ролик на нём
    if bp and mode != 'tex':
        mode = 'one'
    if mode in ('one', 'tex'):   # 🖼 одно фото на весь ролик: своё фото из банка → поиск по «миру» песни, потом по запросу первой строки; у всех строк — один клип p00
        lines = [l for l in song.get('lines') or [] if isinstance(l, dict)]
        own = next((l['bk'] for l in lines if isinstance(l.get('bk'), dict) and l['bk'].get('k') == 'p' and re.match(r'^[A-Za-z0-9_-]{10,200}$', str(l['bk'].get('f', '')))), None)
        c = None
        if bp and bp.get('src') == 'unsplash' and re.match(r'^[\w-]{3,40}$', str(bp.get('id', ''))) and str(bp.get('url', '')).startswith('https://images.unsplash.com/'):
            u = str(bp['url'])
            c = {'kind': 'photo', 'src': 'unsplash', 'url': u + ('&' if '?' in u else '?') + 'w=1080&fm=jpg&q=85', 'by': str(bp.get('by', ''))[:60], 'id': str(bp['id']), 'q': 'выбрано в студии'}
            if us:   # правило Unsplash API: отметить скачивание
                try:
                    get(f'https://api.unsplash.com/photos/{bp["id"]}/download', {'Authorization': 'Client-ID ' + us})
                except Exception:
                    pass
        elif bp and bp.get('src') == 'tg' and re.match(r'^[A-Za-z0-9_-]{10,200}$', str(bp.get('f', ''))):
            own = {'f': str(bp['f']), 'k': 'p'}
        if c:
            pass
        elif own:
            c = {'kind': 'photo', 'src': 'tg', 'url': 'tg:' + own['f'], 'by': 'own', 'id': hashlib.sha256(own['f'].encode()).hexdigest()[:16], 'q': 'own'}
        else:
            q1 = ' '.join(re.sub(r'[^a-z0-9 \-]', ' ', str((lines[0] if lines else {}).get('q') or '').lower()).split())
            tex = ' '.join(re.sub(r'[^a-z0-9 \-]', ' ', str(song.get('texture') or '').lower()).split())
            qs1 = [tex + ' texture', tex, 'dark texture macro'] if mode == 'tex' and tex else (['dark grunge texture macro'] if mode == 'tex' else [world, q1, ' '.join(q1.split()[:2])])
            if mode == 'tex' and us:   # 🪵 из нескольких фото — самое похожее на фактуру образцов (кора: тёплая, контрастная, с бороздами)
                wood = not tex or re.search(r'bark|wood|tree|timber|log', tex)
                tq = ([tex + ' texture'] if tex else []) + (['brown tree bark texture close up', 'tree bark macro'] if wood else [tex + ' macro'])
                got = unsplash_tex([x for x in tq if x.strip()], used, us, get, rnd, warm=bool(wood))
                if got:
                    c = dict(got[1], id=got[0][1])
            for q in ([] if c else [x for x in qs1 if x]):
                for f in ([lambda: unsplash_photo(q, used, us, get, rnd)] if us else []) + [lambda: openverse_photo(q, used, get, rnd)] + ([lambda: pexels_photo(q, used, pk, get, rnd)] if pk else []):
                    got = f()
                    if got:
                        c = dict(got[1], id=got[0][1], q=q)
                        break
                if c:
                    break
        if not c:
            say('одно фото: ничего не нашлось — по строкам')
            mode = 'photo'
        else:
            if mode == 'tex':   # 🪵 фактуру растягиваем на всю плоскость — берём крупнее
                c = dict(c, tex=1, url=str(c['url']).replace('w=1080&', 'w=1800&'))
            for i, l in enumerate(lines):
                if U_text(l):
                    out['clips'].append(dict(c, line=i, d='p00', text=l.get('text', ''), tags=words(l.get('text', ''))[:4]))
            if mode == 'tex':   # 🔬 обложка для нырка в начале и в конце (петля): фото мотива песни; не нашлось — стиль нырнёт в саму фактуру
                used.add(('us', c['id'])); used.add(('ov', c['id']))
                for q in [x for x in [world, ' '.join(re.sub(r'[^a-z0-9 \-]', ' ', str((lines[0] if lines else {}).get('q') or '').lower()).split())] if x]:
                    got = (unsplash_photo(q, used, us, get, rnd) if us else None) or openverse_photo(q, used, get, rnd)
                    if got:
                        out['clips'].append(dict(got[1], id=got[0][1], q=q, line=-1, d='p01', text='', tags=[], intro=1))
                        say(f'обложка «{q}» → {got[1]["src"]} {got[0][1]}')
                        break
            say(f'{"фактура" if mode == "tex" else "одно фото на весь ролик"} «{c["q"]}» → {c["src"]} {c["id"]}')
            return out
    for i, l in enumerate(song.get('lines') or []):
        ws = words(l.get('text', ''))
        if not ws:
            continue
        # 🎞 запрос от нейросети (бот: SmmSong::clipPrompt) — английский, «что в кадре»; запасные: его первые 2 слова, общий «мир» песни; нет — по словам строки
        aq = re.sub(r'[^a-z0-9 \-]', ' ', str(l.get('q') or '').lower()).split()
        if aq:
            qs = [(' '.join(aq), 'en')] + ([(' '.join(aq[:2]), 'en')] if len(aq) > 2 else []) + ([(world, 'en')] if world else [])
        else:
            qs = [(' '.join(ws[:2]), 'ru')] + ([(max(ws[:2], key=len), 'ru')] if len(ws) > 1 else [])
        bk = l.get('bk') if isinstance(l.get('bk'), dict) else None
        if bk and re.match(r'^[A-Za-z0-9_-]{10,200}$', str(bk.get('f', ''))):   # 🗂 своё фото/видео владельца (фон-банк бота) — первым
            fid = str(bk['f'])
            c = {'kind': 'photo' if bk.get('k') == 'p' else 'video', 'src': 'tg', 'url': 'tg:' + fid, 'w': 720, 'h': 1280, 'dur': 0, 'by': 'own',
                 'line': i, 'd': f'p{len(out["clips"]):02d}', 'id': hashlib.sha256(fid.encode()).hexdigest()[:16], 'text': l.get('text', ''), 'tags': ws[:4], 'q': 'own'}
            out['clips'].append(c)
            say(f'строка {i + 1} → своё {"фото" if c["kind"] == "photo" else "видео"} из фон-банка')
            continue
        want = line_kind(mode, i)
        order = [want, 'video' if want == 'photo' else 'photo'] if mode != 'video' else ['video']
        got = None
        for kind in order:
            for q, lang in qs:
                tries = []
                if kind == 'photo':
                    if us and lang == 'en': tries.append(lambda: unsplash_photo(q, used, us, get, rnd))
                    if lang == 'en': tries.append(lambda: openverse_photo(q, used, get, rnd))
                    if pk and lang == 'en': tries.append(lambda: pexels_photo(q, used, pk, get, rnd))
                else:
                    if pk and lang == 'en': tries.append(lambda: pexels_video(q, used, pk, get, rnd))
                    if key: tries.append(lambda: pixabay_video(q, lang, used, key, get, rnd))
                for t in tries:
                    got = t()
                    if got:
                        break
                if got:
                    break
            if got:
                break
        if got:
            uid, c = got
            used.add(uid)
            c.update({'line': i, 'd': f'p{len(out["clips"]):02d}', 'id': uid[1], 'text': l.get('text', ''), 'tags': ws[:4], 'q': q})
            out['clips'].append(c)
            say(f'строка {i + 1} «{q}» → {"фото" if c["kind"] == "photo" else "видео"} {c["src"]} {uid[1]}' + (f' ({c["w"]}×{c["h"]}, {c.get("dur")} с)' if c['kind'] == 'video' else ''))
        else:
            say(f'строка {i + 1} «{qs[0][0]}» — ничего, будет Mixkit')
        if photos and key:
            for q, lang in qs:
                d = api(API_I, {'q': q[:100], 'lang': lang, 'safesearch': 'true', 'per_page': 10, 'image_type': 'photo', 'orientation': 'vertical'}, key, get)
                hs = [h for h in d.get('hits') or [] if h.get('id') not in used_i and str(h.get('largeImageURL', '')).startswith('https://')]
                if hs and rnd:
                    rnd.shuffle(hs)
                if hs:
                    used_i.add(hs[0]['id'])
                    out['photos'].append({'line': i, 'id': hs[0]['id'], 'url': hs[0]['largeImageURL']})
                    break
    nf = sum(1 for c in out['clips'] if c['kind'] == 'photo')
    say(f'фон {len(out["clips"])} из {len(song.get("lines") or [])} строк (фото {nf}, видео {len(out["clips"]) - nf})' + (f', фото-стиль {len(out["photos"])}' if photos else ''))
    return out


def song_seed(song: dict) -> int:
    """🎲 зерно: SONG.opts.seed, у микса — seed первой части, где он есть (song.py кладёт части в song.mix → mix.json)"""
    o = song.get('opts') if isinstance(song.get('opts'), dict) else {}
    if isinstance(o.get('seed'), int) and o['seed'] > 0:
        return o['seed']
    for x in ((song.get('mix') or {}).get('segs') or []) if isinstance(song.get('mix'), dict) else []:
        oo = x.get('o') if isinstance(x, dict) and isinstance(x.get('o'), dict) else {}
        if isinstance(oo.get('seed'), int) and oo['seed'] > 0:
            return oo['seed']
    return 0


def read_song(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    s = open(path, encoding='utf-8').read()
    m = re.search(r'window\.SONG\s*=\s*(\{.*\})\s*;?', s, re.S)
    try:
        return json.loads(m.group(1)) if m else json.loads(s)
    except ValueError:
        return {}


def download(url: str, dest: str) -> bool:
    if os.path.exists(dest) and os.path.getsize(dest) > 10000:
        return True
    try:
        data = http_get(url, None, 120)
    except Exception as e:
        say('не скачал:', type(e).__name__)
        return False
    if len(data) < 10000:
        return False
    open(dest, 'wb').write(data)
    return True


def tg_url(fid: str) -> str:
    tok = os.environ.get('TG_TOKEN', '').strip()
    if not tok or not re.match(r'^[A-Za-z0-9_-]{10,200}$', fid):
        return ''
    try:
        d = json.loads(http_get(f'https://api.telegram.org/bot{tok}/getFile?file_id={fid}', None, 30).decode('utf-8'))
    except Exception as e:
        say('getFile не прошёл:', type(e).__name__)
        return ''
    fp = str((d.get('result') or {}).get('file_path', ''))
    return f'https://api.telegram.org/file/bot{tok}/{fp}' if d.get('ok') and re.match(r'^[\w\-/.]+$', fp) and '..' not in fp else ''


def fetch(p: dict, styles: str) -> dict:
    os.makedirs(CACHE, exist_ok=True)
    clips, photos = [], []
    done = {}   # 🖼 одно фото на весь ролик: у всех строк папка p00 — качаем и режем один раз
    for c in p.get('clips') or []:
        if c.get('d') in done:
            if done[c['d']]:
                clips.append(dict(done[c['d']], line=int(c.get('line', 0)), text=str(c.get('text', ''))[:90]))
            continue
        if not re.match(r'^p\d{2}$', str(c.get('d', ''))) or not re.match(r'^[A-Za-z0-9_-]{1,40}$', str(c.get('id', ''))):
            continue
        if str(c.get('url', '')).startswith('tg:'):   # 🗂 своё из фон-банка: Telegram отдаёт файл боту по токену (до 20 МБ); адрес с токеном не печатаем
            u = tg_url(str(c['url'])[3:])
            if not u:
                say(f'своё для строки {int(c.get("line", 0)) + 1} не скачалось (нет токена или файл больше 20 МБ)')
                continue
            c = dict(c, url=u)
        if not str(c.get('url', '')).startswith('https://'):
            continue
        out = os.path.join(styles, 'clips', c['d'])
        if c.get('kind') == 'photo':   # 📷 фото — один кадр 0001.jpg (clipFrame при n=1 всегда даёт 1); движение делает стиль
            src = os.path.join(CACHE, 'i-' + hashlib.sha256(str(c['id'] if c.get('src') == 'tg' else c['url']).encode()).hexdigest()[:20] + '.jpg')
            if not download(c['url'], src):
                continue
            subprocess.run(['rm', '-rf', out])
            os.makedirs(out, exist_ok=True)
            sz = '1440:2560' if c.get('tex') else '720:1280'
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', src, '-vf', f'scale={sz}:force_original_aspect_ratio=increase,crop={sz}', '-q:v', '2', os.path.join(out, '0001.jpg')])
            done[c['d']] = None
            if os.path.exists(os.path.join(out, '0001.jpg')):
                clips.append({'d': c['d'], 'n': 1, 'photo': 1, 'line': int(c['line']), 'text': str(c.get('text', ''))[:90], 'tags': [str(t)[:30] for t in c.get('tags') or []][:4]} | ({'intro': 1} if c.get('intro') else {}))
                done[c['d']] = clips[-1]
            continue
        src = os.path.join(CACHE, f'v{c.get("src", "pixabay")}{re.sub(r"[^A-Za-z0-9]", "", str(c["id"]))}-{int(c["w"])}.mp4')
        if not download(c['url'], src):
            continue
        subprocess.run(['rm', '-rf', out])
        os.makedirs(out, exist_ok=True)
        dur = float(c.get('dur') or 0)
        ss = 1.0 if dur > CLIP_SEC + 2.5 else 0.3 if dur > CLIP_SEC + 0.6 else 0   # у стока первая секунда часто статичная или затемнение
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', str(ss), '-t', str(CLIP_SEC), '-i', src, '-an',
                        '-vf', 'fps=30,scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280', '-q:v', '3', os.path.join(out, '%04d.jpg')])
        n = len([f for f in os.listdir(out) if f.endswith('.jpg')])
        if n >= 10:
            clips.append({'d': c['d'], 'n': n, 'line': int(c['line']), 'text': str(c.get('text', ''))[:90], 'tags': [str(t)[:30] for t in c.get('tags') or []][:4]})
    for k, ph in enumerate(p.get('photos') or []):
        if not str(ph.get('url', '')).startswith('https://'):
            continue
        os.makedirs(os.path.join(styles, 'clips', 'pimg'), exist_ok=True)
        dest = os.path.join(styles, 'clips', 'pimg', f'{k:02d}.jpg')
        if download(ph['url'], dest):
            photos.append({'line': int(ph['line']), 'src': f'clips/pimg/{k:02d}.jpg'})
    js = os.path.join(styles, 'song.js')
    with open(js, 'a', encoding='utf-8') as f:
        f.write('window.CLIPS_PX=' + json.dumps(clips, ensure_ascii=False) + ';\n')
        if photos:
            f.write('window.PHOTOS_PX=' + json.dumps(photos, ensure_ascii=False) + ';\n')
    say(f'кадры: {len(clips)} клипов, {len(photos)} фото')
    return {'clips': clips, 'photos': photos}


def selftest():
    def v(w, h, size=5_000_000):
        return {'url': f'https://cdn.example/{w}x{h}.mp4', 'width': w, 'height': h, 'size': size}
    resp = {
        'ночь город': {'hits': [{'id': 1, 'duration': 10, 'videos': {'large': v(1920, 1080), 'medium': v(1280, 720), 'small': v(960, 540)}},
                                 {'id': 2, 'duration': 8, 'videos': {'large': v(2160, 3840, 90_000_000), 'medium': v(1080, 1920), 'small': v(720, 1280)}}]},
        'ночь': {'hits': [{'id': 2, 'duration': 8, 'videos': {'small': v(720, 1280)}}, {'id': 3, 'duration': 2, 'videos': {'small': v(1280, 720)}}]},
        'любовь': {'hits': []}, 'огонь': {'hits': [{'id': 4, 'duration': 6, 'videos': {'tiny': v(640, 360)}}]},
    }
    asked = []

    def get(url, headers=None):
        if 'unsplash' in url or 'pexels' in url or 'openverse' in url:
            return fake_h(url, headers)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        asked.append(q['q'][0])
        assert q['key'] == ['K'] and q['lang'] == (['en'] if re.match(r'^[a-z0-9 \-]+$', q['q'][0]) else ['ru']) and q['safesearch'] == ['true']
        return json.dumps(resp.get(q['q'][0], {'hits': []})).encode()
    global CACHE
    import tempfile
    CACHE = tempfile.mkdtemp()
    song = {'lines': [{'t': 0.2, 'e': 2, 'text': 'Ночь, город (yeah) и я'}, {'t': 2, 'e': 4, 'text': 'Город, ночь'}, {'t': 4, 'e': 6, 'text': 'Любовь'}, {'t': 6, 'e': 8, 'text': 'огонь'}, {'t': 8, 'e': 9, 'text': 'oh yeah'}]}
    r = pick(song, 'K', get=get)
    c = r['clips']
    assert words('Ночь, город (yeah) и я') == ['ночь', 'город'], words('Ночь, город (yeah) и я')
    assert [(x['line'], x['id']) for x in c] == [(0, 2), (3, 4)], c   # строка 1: вертикальное (не горизонтальное и не 4K 90 МБ); 2 и 3 — ничего (Mixkit); 4 — что есть
    assert c[0]['w'] == 720 and c[0]['h'] == 1280 and c[0]['d'] == 'p00' and c[1]['d'] == 'p01', c   # самый лёгкий вертикальный ≥ 720
    assert 'город' in asked and 'K' not in ''.join(x['q'] for x in c)
    assert pick(song, '', get=get) == {'clips': [], 'photos': []}
    n = len(asked)
    pick(song, 'K', get=get)
    assert len(asked) == n, 'кэш на сутки'
    # 🎲: с seed — выдача шире (30, popular/latest), выбор не всегда первый; одно и то же зерно — те же клипы
    many = {'hits': [{'id': 100 + k, 'duration': 8, 'videos': {'small': v(720, 1280)}} for k in range(30)]}
    resp.update({'один два': many, 'один': many})
    s1 = {'lines': [{'t': 0, 'e': 2, 'text': 'один два'}], 'opts': {'seed': 0}}
    base = pick(s1, 'K', get=get)['clips'][0]['id']
    ids = {pick(dict(s1, opts={'seed': sd}), 'K', get=get)['clips'][0]['id'] for sd in range(1, 9)}
    assert base == 100 and len(ids) >= 3, (base, ids)
    assert pick(dict(s1, opts={'seed': 7}), 'K', get=get) == pick(dict(s1, opts={'seed': 7}), 'K', get=get)
    assert song_seed({'mix': {'segs': [{'o': {}}, {'o': {'seed': 9}}]}}) == 9 and song_seed({}) == 0
    # 🎞 запрос от нейросети (q у строки, world у песни): по-английски, сначала полный, потом 2 слова, потом мир; без q — как раньше по словам
    resp.update({'rain window night': {'hits': []}, 'rain window': {'hits': [{'id': 50, 'duration': 6, 'videos': {'small': v(720, 1280)}}]},
                 'empty street night': {'hits': [{'id': 51, 'duration': 6, 'videos': {'small': v(720, 1280)}}]}})
    sq = {'world': 'Empty street, night!', 'lines': [{'t': 0, 'e': 2, 'text': 'Вижу огни', 'q': 'Rain window night'}, {'t': 2, 'e': 4, 'text': 'Сидит всю ночь', 'q': 'zzz'}]}
    asked.clear()
    cq = pick(sq, 'K', get=get)['clips']
    assert [(x['line'], x['id'], x['q']) for x in cq] == [(0, 50, 'rain window'), (1, 51, 'empty street night')], cq
    assert asked == ['rain window night', 'rain window', 'zzz', 'empty street night'], asked
    # 📷 Unsplash / Pexels: ключ в заголовке; mix — чётные строки фото, нечётные видео; нет фото — берём видео; download_location отмечается
    hdr = []
    def fake_h(url, headers):
        hdr.append((urllib.parse.urlsplit(url).netloc, (headers or {}).get('Authorization')))
        qs_ = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        qq = (qs_.get('query') or qs_.get('q') or [''])[0]
        if 'unsplash.com/search' in url:
            return json.dumps({'results': [] if qq == 'no photo' else [{'id': 'u1', 'urls': {'regular': 'https://images.unsplash.com/x?ixid=1'}, 'user': {'name': 'Ann'}, 'links': {'download_location': 'https://api.unsplash.com/photos/u1/download'}}]}).encode()
        if 'unsplash.com/photos' in url:
            return b'{}'
        if 'openverse' in url:
            return json.dumps({'results': [{'id': 'o1', 'url': 'https://live.staticflickr.com/1/a.jpg', 'height': 2000, 'license': 'by', 'creator': 'X'},
                                           {'id': 'o2', 'url': 'https://live.staticflickr.com/1/b.jpg', 'height': 2000, 'license': 'cc0', 'creator': 'Y'}] if qq == 'no photo' else []}).encode()
        if 'pexels.com/videos' in url:
            return json.dumps({'videos': [{'id': 77, 'duration': 9, 'user': {'name': 'Bo'}, 'video_files': [{'link': 'https://videos.pexels.com/a.mp4', 'width': 1080, 'height': 1920, 'file_type': 'video/mp4'}, {'link': 'https://videos.pexels.com/b.mp4', 'width': 720, 'height': 1280, 'file_type': 'video/mp4'}]}]}).encode()
        return json.dumps({'photos': []}).encode()
    sm = {'lines': [{'t': 0, 'e': 2, 'text': 'раз', 'q': 'rain window'}, {'t': 2, 'e': 4, 'text': 'два', 'q': 'car night'}, {'t': 4, 'e': 6, 'text': 'три', 'q': 'no photo'}]}
    cm = pick(dict(sm, opts={'bg': 'mix'}), '', get=get, keys={'unsplash': 'US', 'pexels': 'PK'}, style='19-glubina-video.html')['clips']
    assert [(x['line'], x['kind'], x['src'], x['id']) for x in cm] == [(0, 'photo', 'unsplash', 'u1'), (1, 'video', 'pexels', 77), (2, 'photo', 'openverse', 'o2')], cm   # строка 3: в Unsplash пусто → Openverse, только CC0 (не CC BY)
    assert cm[0]['kind'] == 'photo' and cm[0]['url'].endswith('&w=1080&fm=jpg&q=85') and cm[0]['by'] == 'Ann' and cm[1]['kind'] == 'video' and cm[1]['w'] == 720 and cm[1]['url'].endswith('b.mp4'), cm
    assert ('api.unsplash.com', 'Client-ID US') in hdr and ('api.pexels.com', 'PK') in hdr and any(h[0] == 'api.unsplash.com' for h in hdr[1:2]), hdr
    assert [x['kind'] for x in pick(dict(sm, opts={'bg': 'photo'}), '', get=get, keys={'unsplash': 'US2'})['clips']][:1] == ['photo']
    assert {x['kind'] for x in pick(sm, '', get=get, keys={'pexels': 'PK'})['clips']} == {'video'}   # без стиля — видео, как раньше
    assert not any(h[0] == 'api.openverse.org' and h[1] for h in hdr), 'Openverse — без ключа'
    # 🗂 фон-банк: строка с bk — своё (без поиска и без ключей), tg-адрес; без токена tg_url пуст
    sb = {'lines': [{'t': 0, 'e': 2, 'text': 'раз', 'bk': {'f': 'BAACAgIAAxkBAAIB', 'k': 'v'}}, {'t': 2, 'e': 4, 'text': 'два', 'bk': {'f': 'bad id!', 'k': 'p'}}]}
    cb = pick(sb, '', get=get)['clips']
    assert len(cb) == 1 and cb[0]['src'] == 'tg' and cb[0]['url'] == 'tg:BAACAgIAAxkBAAIB' and cb[0]['kind'] == 'video' and re.match(r'^[0-9a-f]{16}$', cb[0]['id']), cb
    os.environ.pop('TG_TOKEN', None)
    assert tg_url('BAACAgIAAxkBAAIB') == ''
    # 🖼 одно фото: один поиск по «миру», у всех строк p00; своё фото из банка — вместо поиска
    s1 = {'world': 'rain window', 'opts': {'bg': 'one'}, 'lines': [{'t': 0, 'e': 2, 'text': 'раз', 'q': 'x'}, {'t': 2, 'e': 4, 'text': 'два', 'q': 'y'}, {'t': 4, 'e': 5, 'text': 'oh yeah'}]}
    c1 = pick(s1, '', get=get, keys={'unsplash': 'US'}, style='19-glubina-video.html')['clips']
    assert [(x['line'], x['d'], x['src'], x['q']) for x in c1] == [(0, 'p00', 'unsplash', 'rain window'), (1, 'p00', 'unsplash', 'rain window')], c1
    s2 = dict(s1, lines=[dict(s1['lines'][0], bk={'f': 'AgACAgIAAxkBAAIC', 'k': 'p'}), s1['lines'][1]])
    c2 = pick(s2, '', get=get, style='19-glubina-video.html')['clips']
    assert {x['src'] for x in c2} == {'tg'} and {x['url'] for x in c2} == {'tg:AgACAgIAAxkBAAIC'} and len(c2) == 2, c2
    # 🖼 фото выбрано в студии: без поиска, download_location отмечается; своё из банка — tg
    hdr.clear()
    c3 = pick({'bgpick': {'src': 'unsplash', 'id': 'abc_1', 'url': 'https://images.unsplash.com/photo-1?ixid=2'}, 'lines': [{'t': 0, 'e': 2, 'text': 'раз'}]}, '', get=get, keys={'unsplash': 'US'})['clips']
    assert len(c3) == 1 and c3[0]['id'] == 'abc_1' and c3[0]['url'].endswith('&w=1080&fm=jpg&q=85') and hdr == [('api.unsplash.com', 'Client-ID US')], (c3, hdr)
    c4 = pick({'bgpick': {'src': 'tg', 'f': 'AgACAgIAAxkBAAID'}, 'lines': [{'t': 0, 'e': 2, 'text': 'раз'}]}, '', get=get)['clips']
    assert c4 and c4[0]['url'] == 'tg:AgACAgIAAxkBAAID', c4
    assert not any('evil' in x['url'] for x in pick({'bgpick': {'src': 'unsplash', 'id': 'x1x', 'url': 'https://evil.example/a.jpg'}, 'lines': [{'t': 0, 'e': 2, 'text': 'раз', 'q': 'rain window'}]}, '', get=get, keys={'unsplash': 'US'})['clips'])
    # 🪵 фактура: поиск «<материал> texture», у всех строк один клип
    ct = pick({'texture': 'Tree Bark', 'lines': [{'t': 0, 'e': 2, 'text': 'раз'}, {'t': 2, 'e': 3, 'text': 'два'}]}, '', get=get, keys={'unsplash': 'US'}, style='19-glubina-video.html')['clips']
    assert [(x['d'], x['q']) for x in ct] == [('p00', 'tree bark texture'), ('p00', 'tree bark texture')], ct
    # 🔬 фактура + обложка для нырка (line -1, intro)
    ci = pick({'texture': 'tree bark', 'world': 'rain window', 'lines': [{'t': 0, 'e': 2, 'text': 'раз'}]}, '', get=get, keys={'unsplash': 'US'}, style='19-glubina-video.html')['clips']
    assert [(x['d'], x.get('intro')) for x in ci] == [('p00', None)], ci   # фейк Unsplash отдаёт одно и то же фото — второе (занятое) не берём, обложки нет
    # 🧊 Объём (20): тоже фактура — тот же подбор, что у 19
    c20 = pick({'texture': 'Tree Bark', 'lines': [{'t': 0, 'e': 2, 'text': 'раз'}, {'t': 2, 'e': 3, 'text': 'два'}]}, '', get=get, keys={'unsplash': 'US'}, style='20-obyom-video.html')['clips']
    assert BG_DEF['20-obyom-video.html'] == 'tex' and [(x['d'], x['q']) for x in c20] == [('p00', 'tree bark texture'), ('p00', 'tree bark texture')], c20
    print('OK', json.dumps([(x['line'], x['id'], x['q']) for x in c], ensure_ascii=False))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'pick':
        sg = read_song(sys.argv[2])
        mj = os.path.join(os.path.dirname(os.path.abspath(sys.argv[2])), 'mix.json')   # 🧪 микс: настройки частей — в mix.json (#o=…)
        if not song_seed(sg) and os.path.exists(mj):
            try:
                segs = json.load(open(mj, encoding='utf-8')).get('segs') or []
                sg['mix'] = {'segs': [{'o': json.loads(urllib.parse.unquote(x.get('hash', '')[3:]))} for x in segs if str(x.get('hash', '')).startswith('#o=')]}
            except (ValueError, AttributeError):
                pass
        r = pick(sg, os.environ.get('PIXABAY_KEY', '').strip(), '--photos' in sys.argv, keys={'unsplash': os.environ.get('UNSPLASH_KEY', ''), 'pexels': os.environ.get('PEXELS_KEY', '')}, style=os.environ.get('STYLE', ''))
        json.dump(r, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False)
    elif cmd == 'fetch':
        p = json.load(open(sys.argv[2], encoding='utf-8')) if os.path.exists(sys.argv[2]) else {}
        fetch(p if isinstance(p, dict) else {}, sys.argv[3])
    elif cmd == 'selftest':
        selftest()
    else:
        print(__doc__)


if __name__ == '__main__':
    main()

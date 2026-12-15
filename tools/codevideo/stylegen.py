#!/usr/bin/env python3
"""🧪 «Стиль по ролику» (GitHub Actions, .github/workflows/style-gen.yml). Запускает бот: smm_sgen_start → Worker /ghdispatch.
   python3 stylegen.py <payload.json> <рабочая папка>
   payload: job, cb (адрес бота public/actions.php), chat_id, url | file_id — присланный ролик, wish — что взять/поправить, base — прошлая версия (u<id>.html) для «🔁 Переделать».
   1) ролик (tools/research/reel.py: yt-dlp / Telegram / Яндекс Диск) → склейки, динамика, сдвиг камеры (фазовая корреляция), текст на экране по времени (tesseract 2 к/с), 16–20 кадров;
   2) промпт (tools/codevideo/stylecheck.php ← app/lib/SmmSongStyle.php: контракт, common.js, clips.js, 2 наших стиля-образца) → Opus (GenAPI) с кадрами;
   3) проверка: stylecheck.php validate + живая проверка preview.js (READY, без ошибок и сети, кадр зависит только от t); не прошла — одна попытка «исправь» (без картинок), если укладываемся в потолок цены;
   4) превью на демо-песне: 8 кадров листом + черновик 540p → владельцу в Telegram; файл — в ветку user-styles (styles/u<job>.html, оттуда берёт song-reel.yml);
   5) результат (html, название, цена) → боту, бот присылает кнопки ✅ Добавить / 🔁 Переделать / ❌.
   Локально (сухой прогон): NF_LOCAL=1 GENAPI_FAKE=<файл ответа> payload.path=<видео> — без сети, Telegram и git (печатает, что отправил бы)."""
import base64, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
STYLES = os.path.join(HERE, 'styles')
sys.path.insert(0, os.path.join(ROOT, 'tools', 'research'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'video'))
import reel  # noqa: E402
from common import callback, say, tg  # noqa: E402

GENAPI = 'https://api.gen-api.ru/api/v1'
MODEL = 'claude-opus-5-5'
MAX_TOKENS = 12000
# ₽ по токенам, если GenAPI не прислал цену — те же числа, что SmmSongStyle::USD_IN/USD_OUT/RUB_USD
USD_IN, USD_OUT, RUB_USD = 4.0, 20.0, 140.0
MAX_RUB = float(os.environ.get('STYLE_MAX_RUB', '50'))
FIX_RUB = 15.0          # примерная цена попытки «исправь» (без картинок)
LOOK = 90               # смотрим первые 90 с
MAX_FRAMES = 20
DEMO_DUR = 23.0         # демо-песня common.js (демо)
PREVIEW_T = [0.6, 3.2, 6.0, 9.0, 12.0, 15.5, 19.5, 22.6]
LOCAL = os.environ.get('NF_LOCAL') == '1'


class Fail(Exception):
    pass


def run(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)


# 🔐 Чужой код (стиль писала нейросеть по чужому ролику) запускаем без секретов: браузеру и PHP — окружение без ключей и токенов
SECRET_RE = re.compile(r'TOKEN|KEY|SECRET|HASH|PASS|API_ID|CREDENTIAL|^ACTIONS_|^GITHUB_TOKEN$', re.I)


def clean_env(**extra):
    e = {k: v for k, v in os.environ.items() if not SECRET_RE.search(k)}
    e.update(extra)
    return e


def mmss(t):
    return f'{int(t // 60)}:{t % 60:04.1f}'


# ---------- 1) ролик → факты и кадры ----------
def pick_times(dur, cuts, look):
    end = min(dur, look) - 0.05
    want = [0.1, 0.6, 1.2, 2.0] + [c + 0.15 for c in cuts][:10]
    even = [end * (i + 0.5) / 12 for i in range(12)]
    out = []
    for t in [x for x in want if x < end] + even:
        t = round(max(0.0, min(end, t)), 2)
        if all(abs(t - o) >= 0.45 for o in out):
            out.append(t)
        if len(out) >= MAX_FRAMES:
            break
    return sorted(out)


def camera(path, look, cuts):
    """Сдвиг кадра (px на ширину 720) по секундам — фазовая корреляция соседних кадров 5 к/с, через склейки не считаем"""
    try:
        import numpy as np
    except ImportError:
        return []
    w, h = 144, 256
    r = subprocess.run(['ffmpeg', '-v', 'error', '-t', str(min(look, 40)), '-i', path, '-an', '-vf', f'fps=5,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=gray',
                        '-f', 'rawvideo', '-'], capture_output=True)
    n = len(r.stdout) // (w * h)
    if n < 3:
        return []
    fr = np.frombuffer(r.stdout[:n * w * h], dtype=np.uint8).reshape(n, h, w).astype(np.float32)
    win = np.outer(np.hanning(h), np.hanning(w))
    per = {}
    for i in range(1, n):
        t = i / 5
        if any(abs(t - c) < 0.25 for c in cuts):
            continue
        a, b = np.fft.fft2(fr[i - 1] * win), np.fft.fft2(fr[i] * win)
        x = a * np.conj(b)
        x /= np.abs(x) + 1e-6
        c = np.abs(np.fft.ifft2(x))
        dy, dx = np.unravel_index(int(np.argmax(c)), c.shape)
        dy = dy - h if dy > h // 2 else dy
        dx = dx - w if dx > w // 2 else dx
        s = per.setdefault(int(t), [0.0, 0.0])
        s[0] -= dx * 720 / w
        s[1] -= dy * 720 / w
    return [{'t': k, 'dx': round(v[0]), 'dy': round(v[1])} for k, v in sorted(per.items()) if abs(v[0]) + abs(v[1]) >= 8]


def text_track(path, look):
    """Текст на экране по времени: tesseract на кадрах 2 к/с (первые 30 с) → [{t, e, text}]"""
    if not shutil.which('tesseract'):
        return []
    tmp = os.path.join(os.path.dirname(path), 'ocr')
    os.makedirs(tmp, exist_ok=True)
    run(['ffmpeg', '-v', 'error', '-y', '-t', str(min(look, 30)), '-i', path, '-vf', 'fps=2,scale=720:-2', '-q:v', '3', os.path.join(tmp, '%04d.jpg')])
    ev = []
    for f in sorted(os.listdir(tmp)):
        t = (int(f[:4]) - 1) / 2
        s = reel.ocr(os.path.join(tmp, f))
        if ev and s and (s == ev[-1]['text'] or (len(set(s.split()) & set(ev[-1]['text'].split())) >= max(1, len(s.split()) // 2) and t - ev[-1]['e'] <= 0.6)):
            ev[-1]['e'] = t + 0.5
            if len(s) > len(ev[-1]['text']):
                ev[-1]['text'] = s   # слова добавляются — текст «печатается»
        elif s:
            ev.append({'t': t, 'e': t + 0.5, 'text': s})
    return ev[:40]


def label(src, out, n, t):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(src).convert('RGB')
    im.thumbnail((360, 640))
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype(reel.FONT, 20)
    except OSError:
        font = ImageFont.load_default()
    s = f'#{n} {mmss(t)}'
    d.rectangle([0, 0, 10 + int(d.textlength(s, font=font)), 28], fill=(0, 0, 0))
    d.text((5, 3), s, font=font, fill=(213, 255, 63))
    im.save(out, 'JPEG', quality=80)


def analyze(payload, work):
    os.makedirs(work, exist_ok=True)
    if LOCAL and payload.get('path'):
        path, src = payload['path'], {'platform': 'файл'}
    else:
        try:
            path, src = reel.download(payload, work)
        except reel.Fail as e:
            raise Fail(str(e)) from e
    try:
        v = reel.probe(path)
    except reel.Fail as e:
        raise Fail(str(e)) from e
    look = min(v['duration'], LOOK)
    cuts, motion = reel.scenes(path, look)
    frames = []
    for i, t in enumerate(pick_times(v['duration'], cuts, look)):
        big, small = os.path.join(work, f'b{i:02d}.jpg'), os.path.join(work, f'f{i:02d}.jpg')
        if reel.frame(path, t, big):
            n = len(frames) + 1
            label(big, small, n, t)
            frames.append({'n': n, 't': t, 'file': small, 'cut': any(0 <= t - c <= 0.35 for c in cuts), 'ocr': reel.ocr(big)})
    if not frames:
        raise Fail('Не получилось достать кадры из видео.')
    a = {'video': v, 'src': src, 'cuts': cuts[:80], 'motion': motion[:90], 'cam': camera(path, look, cuts), 'text': text_track(path, look),
         'frames': [{k: f[k] for k in ('n', 't', 'cut', 'ocr')} for f in frames]}
    json.dump(a, open(os.path.join(work, 'analysis.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return a, [f['file'] for f in frames]


# ---------- 2) нейросеть ----------
def rub(usage):
    return round((usage.get('in', 0) * USD_IN + usage.get('out', 0) * USD_OUT) / 1e6 * RUB_USD, 2)


def genapi(prompt, images):
    """→ (текст, цена ₽, usage {in, out}). GENAPI_FAKE=файл — ответ из файла (сухой прогон)."""
    fake = os.environ.get('GENAPI_FAKE', '')
    if fake:
        print('GenAPI (подставной):', len(prompt), 'знаков промпта,', len(images), 'картинок')
        return open(fake, encoding='utf-8').read(), 0.0, {'in': len(prompt) // 3 + 330 * len(images), 'out': 4000}
    key = os.environ.get('GENAPI_KEY', '').strip()
    if not key:
        raise Fail('Нет ключа нейросети (секрет GENAPI_KEY в GitHub).')
    content = [{'type': 'text', 'text': prompt}] + [{'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(open(f, 'rb').read()).decode()}} for f in images]
    body = json.dumps({'messages': [{'role': 'user', 'content': content}], 'max_tokens': MAX_TOKENS, 'is_sync': True}).encode()
    hdr = {'Authorization': 'Bearer ' + key, 'Accept': 'application/json', 'Content-Type': 'application/json'}
    d = {}
    for i in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(f'{GENAPI}/networks/{MODEL}', data=body, headers=hdr, method='POST'), timeout=900) as r:
                d = json.loads(r.read().decode('utf-8'))
            break
        except urllib.error.HTTPError as e:
            print('GenAPI http', e.code, e.read()[:300])
            if e.code == 402:
                raise Fail('На балансе GenAPI закончились деньги — пополни gen-api.ru.') from e
            if e.code < 500 or i:
                raise Fail(f'Нейросеть не приняла задание ({e.code}).') from e
        except Exception as e:
            print('GenAPI:', type(e).__name__, str(e)[:200])
            if i:
                raise Fail('Нейросеть не ответила — попробуй ещё раз позже.') from e
        time.sleep(10)
    res, cost = d.get('response'), d.get('cost')
    if not res and d.get('request_id'):   # длинный ответ — забираем позже
        for _ in range(90):
            time.sleep(10)
            try:
                with urllib.request.urlopen(urllib.request.Request(f'{GENAPI}/request/get/{d["request_id"]}', headers=hdr), timeout=30) as r:
                    g = json.loads(r.read().decode('utf-8'))
            except Exception as e:
                print('GenAPI ждём:', type(e).__name__)
                continue
            if g.get('status') == 'success':
                res, cost = g.get('result') or g.get('response'), g.get('cost', cost)
                break
            if g.get('status') in ('failed', 'error'):
                raise Fail('Нейросеть не справилась — попробуй ещё раз.')
    r0 = (res[0] if isinstance(res, list) and res else res) or {}
    msg = (r0.get('choices') or [{}])[0].get('message') or r0.get('message') or {}
    text = msg.get('content') if isinstance(msg.get('content'), str) else ''.join(c.get('text', '') for c in msg.get('content') or [] if isinstance(c, dict))
    u = r0.get('usage') or d.get('usage') or {}
    usage = {'in': int(u.get('prompt_tokens') or u.get('input_tokens') or 0), 'out': int(u.get('completion_tokens') or u.get('output_tokens') or 0)}
    if not text.strip():
        raise Fail('Нейросеть вернула пустой ответ — попробуй ещё раз.')
    c = float(cost or 0) or rub(usage)
    print(f'GenAPI: {usage["in"]} токенов на входе, {usage["out"]} на выходе, {c} ₽')
    return text, c, usage


# ---------- 3) проверка ----------
def php(*args):
    return run(['php', os.path.join(HERE, 'stylecheck.php'), *args], env=clean_env())


def check(file):
    """Статическая проверка (stylecheck.php) + живая в браузере (preview.js) → список проблем"""
    p = php('validate', os.path.join(STYLES, file))
    probs = [x for x in p.stdout.splitlines() if x.strip()]
    if probs:
        return probs, []
    r = run(['node', os.path.join(HERE, 'preview.js'), STYLES, file, os.path.join(STYLES, 'fr_pv', file), ','.join(map(str, PREVIEW_T))], timeout=240, env=clean_env())
    try:
        j = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return ['браузер не смог открыть стиль: ' + (r.stderr or '')[-200:]], []
    return j.get('problems') or [], j.get('shots') or []


def make_style(payload, a, frames, work, prev):
    cost, usage, tries = 0.0, {'in': 0, 'out': 0}, 0
    wish = os.path.join(work, 'wish.txt')
    open(wish, 'w', encoding='utf-8').write(str(payload.get('wish') or ''))
    pv = os.path.join(work, 'prev.html')
    if prev:
        open(pv, 'w', encoding='utf-8').write(prev)
    pr = os.path.join(work, 'prompt.txt')
    r = php('prompt', os.path.join(work, 'analysis.json'), pr, wish, pv if prev else '')
    if r.returncode:
        raise Fail('Не собрался промпт: ' + r.stderr[-200:])
    prompt, imgs = open(pr, encoding='utf-8').read(), frames
    html_tmp, meta_f = os.path.join(work, 'style.html'), os.path.join(work, 'meta.json')
    probs, shots, meta = ['ещё не было ответа'], [], {}
    while tries < 2:
        tries += 1
        text, c, u = genapi(prompt, imgs)
        cost += c
        usage = {'in': usage['in'] + u['in'], 'out': usage['out'] + u['out']}
        open(os.path.join(work, f'answer{tries}.txt'), 'w', encoding='utf-8').write(text)
        x = php('extract', os.path.join(work, f'answer{tries}.txt'), html_tmp, meta_f)
        if x.returncode:
            probs = ['в ответе нет HTML-файла целиком (возможно, обрезан)']
        else:
            meta = json.load(open(meta_f, encoding='utf-8'))
            file = f'u{int(payload["job"])}' + ('-video' if meta.get('video') else '') + '.html'
            shutil.copy(html_tmp, os.path.join(STYLES, file))
            probs, shots = check(file)
        print(f'попытка {tries}: ' + ('✅ проверку прошёл' if not probs else 'проблемы: ' + '; '.join(probs)))
        if not probs:
            return {'file': file, 'meta': meta, 'shots': shots, 'cost': round(cost, 2), 'usage': usage, 'tries': tries}
        if x.returncode or cost + FIX_RUB > MAX_RUB:   # нет файла (заново с картинками — дороже потолка) или денег на исправление нет
            break
        pf = os.path.join(work, 'problems.txt')
        open(pf, 'w', encoding='utf-8').write('\n'.join(probs))
        php('fix', html_tmp, pf, pr)
        prompt, imgs = open(pr, encoding='utf-8').read(), []   # исправление — без картинок, дешевле
    raise Fail('Нейросеть сделала стиль с ошибками (' + '; '.join(probs[:3]) + '). Попробуй ещё раз или другой ролик.', cost)


# ---------- 4) превью, ветка, Telegram ----------
def sheet(shots, out):
    from PIL import Image
    ims = [Image.open(f).convert('RGB') for f in shots][:8]
    w, h = 360, 640
    s = Image.new('RGB', (4 * w + 3 * 6, 2 * h + 6), (20, 20, 20))
    for i, im in enumerate(ims):
        im = im.resize((w, h))
        s.paste(im, ((i % 4) * (w + 6), (i // 4) * (h + 6)))
    s.save(out, 'JPEG', quality=82)
    return out


def draft_video(file, work):
    fr = os.path.join(STYLES, 'fr_sg')
    shutil.rmtree(fr, ignore_errors=True)
    env = clean_env(SCENE=file, FR='fr_sg', DSF='0.75', T=str(DEMO_DUR), NO_NET='1')   # без секретов и без сети (rec.js NO_NET)
    r = run(['node', os.path.join(HERE, 'rec.js'), STYLES, '30'], env=env, timeout=900)
    if r.returncode:
        print('черновик:', r.stderr[-300:])
        return ''
    out = os.path.join(work, 'draft.mp4')
    run(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', os.path.join(fr, '%05d.jpg'), '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-crf', '26', '-an', '-movflags', '+faststart', out])
    return out if os.path.exists(out) else ''


def git(*args, env=None):
    # checkout без сохранённого ключа (persist-credentials: false) — ключ только для fetch/push ветки user-styles, через окружение git, не в аргументах
    tok = os.environ.get('GH_PUSH_TOKEN', '')
    e = dict(env or os.environ)
    if tok and args and args[0] in ('fetch', 'push'):
        e.update(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='http.https://github.com/.extraheader',
                 GIT_CONFIG_VALUE_0='AUTHORIZATION: basic ' + base64.b64encode(f'x-access-token:{tok}'.encode()).decode())
    return run(['git', '-C', ROOT, *args], env=e)


def push(file, name):
    """Файл стиля → ветка user-styles (styles/<файл>) без checkout: hash-object + свой индекс + commit-tree; гонка — заново"""
    if LOCAL or os.environ.get('STYLE_PUSH') != '1':
        print('ветка user-styles: пропускаю (локально)')
        return True
    env = dict(os.environ, GIT_AUTHOR_NAME='style-gen', GIT_AUTHOR_EMAIL='actions@github.com', GIT_COMMITTER_NAME='style-gen', GIT_COMMITTER_EMAIL='actions@github.com',
               GIT_INDEX_FILE=os.path.join(ROOT, '.git', 'sg-index'))
    blob = git('hash-object', '-w', os.path.join(STYLES, file)).stdout.strip()
    for i in range(4):
        base = git('rev-parse', '-q', '--verify', 'FETCH_HEAD').stdout.strip() if git('fetch', '-q', '--depth=1', 'origin', 'user-styles').returncode == 0 else ''
        try:
            os.remove(env['GIT_INDEX_FILE'])
        except OSError:
            pass
        if base:
            git('read-tree', base, env=env)
        git('update-index', '--add', '--cacheinfo', f'100644,{blob},styles/{file}', env=env)
        tree = git('write-tree', env=env).stdout.strip()
        c = git('commit-tree', tree, *(['-p', base] if base else []), '-m', f'🧪 Стиль {file}: {name}', env=env).stdout.strip()
        r = git('push', '-q', 'origin', f'{c}:refs/heads/user-styles')
        if r.returncode == 0:
            print('ветка user-styles:', file, c[:8])
            return True
        print('push:', r.stderr[-200:])
        time.sleep(3 + 3 * i)
    return False


def prev_html(base):
    if not base or not re.match(r'^u\d{3,12}(-video|-foto)?\.html$', base):
        return ''
    d = os.environ.get('STYLE_PREV_DIR', '')
    if d:
        f = os.path.join(d, base)
        return open(f, encoding='utf-8').read() if os.path.exists(f) else ''
    if git('fetch', '-q', '--depth=1', 'origin', 'user-styles').returncode:
        return ''
    return git('show', f'FETCH_HEAD:styles/{base}').stdout


def main(pfile, work):
    t0 = time.time()
    payload = json.load(open(pfile, encoding='utf-8'))
    chat, cb, job = payload.get('chat_id'), str(payload.get('cb') or ''), int(payload.get('job') or 0)
    cost = 0.0
    try:
        if job <= 0:
            raise Fail('нет номера задания')
        a, frames = analyze(payload, work)
        print(f'ролик: {a["video"]["duration"]} с, склеек {len(a["cuts"])}, кадров {len(frames)}, текст {len(a["text"])}, камера {len(a["cam"])}')
        st = make_style(payload, a, frames, work, prev_html(str(payload.get('base') or '')))
        cost = st['cost']
        file, meta = st['file'], st['meta']
        pic = sheet(st['shots'], os.path.join(work, 'sheet.jpg')) if st['shots'] else ''
        vid = draft_video(file, work)
        if not push(file, meta.get('name', '')):
            raise Fail('Не смог сохранить стиль в GitHub (ветка user-styles) — попробуй ещё раз.', cost)
        if int(chat or 0) > 0:
            if pic:
                tg('sendPhoto', {'chat_id': str(int(chat)), 'caption': f'{meta.get("name")} — новый стиль, кадры на демо-песне'}, {'photo': pic})
            if vid:
                tg('sendVideo', {'chat_id': str(int(chat)), 'caption': f'{meta.get("name")} · черновик 540p на демо-песне', 'supports_streaming': 'true'}, {'video': vid})
        res = {'kind': 'sgen', 'job': job, 'ok': True, 'file': file, 'name': meta.get('name', ''), 'about': meta.get('about', ''), 'video': bool(meta.get('video')),
               'html': open(os.path.join(STYLES, file), encoding='utf-8').read(), 'cost': cost, 'usage': st['usage'], 'tries': st['tries'], 'took_sec': round(time.time() - t0, 1)}
    except Fail as e:
        cost = e.args[1] if len(e.args) > 1 else cost
        res = {'kind': 'sgen', 'job': job, 'ok': False, 'why': str(e.args[0]), 'cost': cost}
    except Exception as e:   # неожиданный сбой — бот всё равно узнаёт (и снимает «в работе»), Actions покажет ошибку
        import traceback
        traceback.print_exc()
        callback(cb, {'kind': 'sgen', 'job': job, 'ok': False, 'why': f'Сбой на GitHub ({type(e).__name__}). Попробуй ещё раз.', 'cost': cost})
        raise
    code = callback(cb, res)
    print('callback:', code, '· итог:', 'ok ' + res.get('file', '') if res['ok'] else 'сбой: ' + res['why'], f'· {cost} ₽ · {round(time.time() - t0)} с')
    if LOCAL:
        json.dump({k: v for k, v in res.items() if k != 'html'}, open(os.path.join(work, 'result.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if code != 200:
        say(chat, ('🧪 Стиль готов, но бот не принял результат (ответ ' + str(code or 'нет связи') + '). Файл сохранён в GitHub: ' + res.get('file', '')) if res['ok'] else '⚠️ ' + res['why'])


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else '/tmp/sg')

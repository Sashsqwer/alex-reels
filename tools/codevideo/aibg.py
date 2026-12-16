"""🤖 Фон от нейросети (GenAPI): картинки (Nano Banana) и видео — реалистичная основа, поверх которой стиль пишет код.
   python3 aibg.py '<json>' <папка>   json: {"model": "nano-banana-2", "items": [{"name": "bark", "prompt": "...", "ratio": "9:16"}]}
   Ключ — секрет GENAPI_KEY. Печатает цену каждого запроса. Файлы: <папка>/<name>.<ext>."""
import json, os, sys, time, urllib.request, urllib.error

API = 'https://api.gen-api.ru/api/v1'


def call(method, url, key, data=None, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, method=method,
                                 headers={'Authorization': 'Bearer ' + key, 'Accept': 'application/json', 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:   # ответ сервиса с причиной (неверные поля и т.п.) — в журнал
        body = e.read().decode('utf-8', 'replace')[:800]
        print(f'HTTP {e.code}: {body}')
        return {'status': 'error', 'http': e.code}


def urls(d):
    out = []
    def walk(x):
        if isinstance(x, str) and x.startswith('https://') and any(e in x.lower() for e in ('.png', '.jpg', '.jpeg', '.webp', '.mp4', '.mov')):
            out.append(x)
        elif isinstance(x, dict):
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    if str(d.get('status', '')).lower() in ('processing', 'starting', 'queued', 'pending', 'in_queue'):
        return []
    walk(d.get('result', d.get('output', d)))
    ins = {str(v) for v in (d.get('parameters') or {}).values() if isinstance(v, str)}   # входные ссылки (картинка для видео) — не результат
    return [u for u in out if u not in ins]


def main():
    job = json.loads(sys.argv[1]); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    key = os.environ.get('GENAPI_KEY', '').strip()
    if not key:
        sys.exit('нет секрета GENAPI_KEY')
    total = 0.0; got = {}
    for name, rid in (job.get('fetch') or {}).items():
        res = {}
        for _ in range(120):
            res = call('GET', f'{API}/request/get/{rid}', key)
            if urls(res) or str(res.get('status', '')).lower() in ('failed', 'error'):
                break
            time.sleep(10)
        us = urls(res); print(f'{name}: заказ {rid} → {len(us)} файл(ов), статус {res.get("status")}' + ('' if us else ' ' + json.dumps(res, ensure_ascii=False)[:600]))
        for i, u in enumerate(us[:2]):
            ext = u.split('?')[0].rsplit('.', 1)[-1][:4]
            urllib.request.urlretrieve(u, os.path.join(out, f'{name}{"" if i == 0 else i}.{ext}')); got[name] = u
    cap = float(job.get('cap', 0) or 0)   # потолок трат на этот запуск, ₽
    for it in job.get('items') or []:
        if cap and total >= cap:
            print(f'стоп: потрачено {total:.2f} ₽ — потолок {cap} ₽'); break
        # "@имя" в значении — ссылка на файл, полученный раньше в этом же запуске (картинка → видео)
        it = {k: (got.get(v[1:], v) if isinstance(v, str) and v.startswith('@') else v) for k, v in it.items()}
        model = it.get('model') or job['model']
        body = {k: v for k, v in it.items() if k not in ('name', 'model', 'ratio')}
        if 'nano-banana' in model:
            body.update({'num_images': 1, 'output_format': 'png', 'aspect_ratio': it.get('ratio', '9:16'), 'resolution': '2K'})
        elif it.get('ratio'):
            body['aspect_ratio'] = it['ratio']
        d = call('POST', f'{API}/networks/{model}', key, body, 120)
        rid = d.get('request_id'); res = d
        print(f'{it["name"]}: заказ request_id={rid}', flush=True)
        if not rid and not urls(d):
            print(f'{it["name"]}: {model} — не принято: {json.dumps(d, ensure_ascii=False)[:600]}'); continue
        for _ in range(180):
            if urls(res) or str(res.get('status', '')).lower() in ('failed', 'error'):
                break
            time.sleep(10)
            res = call('GET', f'{API}/request/get/{rid}', key)
        cost = float(res.get('cost') or d.get('cost') or 0); total += cost
        us = urls(res)
        if us: got[it['name']] = us[0]
        if not us: print(f'{it["name"]}: ответ {json.dumps(res, ensure_ascii=False)[:600]}')
        print(f'{it["name"]}: {model} → {len(us)} файл(ов), цена {cost} ₽, статус {res.get("status")}')
        for i, u in enumerate(us[:2]):
            ext = u.split('?')[0].rsplit('.', 1)[-1][:4]
            urllib.request.urlretrieve(u, os.path.join(out, f'{it["name"]}{"" if i == 0 else i}.{ext}'))
    json.dump(got, open(os.path.join(out, 'urls.json'), 'w'), ensure_ascii=False, indent=1)
    print(f'итого: {total:.2f} ₽')


if __name__ == '__main__':
    main()

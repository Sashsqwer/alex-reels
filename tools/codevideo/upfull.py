#!/usr/bin/env python3
"""💾 Полный файл ролика → сайт (public/reel-up.php) кусками по 8 МБ (лимит PHP на хостинге ~24 МБ), подпись — как у actions.php.
   python3 upfull.py <файл.mp4> <v|a>; env: JOB (задание song), CB (адрес actions.php — рядом reel-up.php), TG_TOKEN. Нет задания — молча выходим.
   Сайт склеивает куски, сверяет размер и sha256 и хранит 7 дней — «💾 Сохранить» в студии отдаёт именно его."""
import hashlib, hmac, os, sys, time, urllib.error, urllib.request

CH = 8 * 1048576


def sign(q, chunk, tok):
    base = '|'.join(str(q[k]) for k in ('job', 'v', 'i', 'n', 'size', 'sha', 'ts')) + '|' + hashlib.sha256(chunk).hexdigest()
    return hmac.new(hashlib.sha256(('ab-actions|' + tok).encode()).hexdigest().encode(), base.encode(), hashlib.sha256).hexdigest()


def main():
    path, v = sys.argv[1], sys.argv[2]
    job, cb, tok = os.environ.get('JOB', ''), os.environ.get('CB', ''), os.environ.get('TG_TOKEN', '').strip()
    if not job.isdigit() or not tok or not os.path.isfile(path) or v not in ('v', 'a') or not (cb.startswith('https://') or os.environ.get('NF_LOCAL') == '1'):
        print('полный файл: пропускаю'); return 0
    data = open(path, 'rb').read()
    url = cb.rsplit('/', 1)[0] + '/reel-up.php'
    n = (len(data) + CH - 1) // CH
    q = {'job': int(job), 'v': v, 'n': n, 'size': len(data), 'sha': hashlib.sha256(data).hexdigest(), 'ts': int(time.time())}
    for i in range(n):
        chunk = data[i * CH:(i + 1) * CH]
        qq = dict(q, i=i)
        req = urllib.request.Request(url + '?' + '&'.join(f'{k}={qq[k]}' for k in ('job', 'v', 'i', 'n', 'size', 'sha', 'ts')), data=chunk, method='POST',
                                     headers={'Content-Type': 'application/octet-stream', 'X-AB-Sign': sign(qq, chunk, tok), 'User-Agent': 'alex-bots-actions'})
        for t in range(3):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    body = r.read().decode()[:40]
                break
            except urllib.error.HTTPError as e:
                print(f'кусок {i + 1}/{n}: HTTP {e.code}'); return 0 if e.code in (403, 410) else 1
            except Exception as e:
                print(f'кусок {i + 1}/{n}: {type(e).__name__}'); time.sleep(5 * (t + 1))
        else:
            return 1
        print(f'кусок {i + 1}/{n}: {body}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

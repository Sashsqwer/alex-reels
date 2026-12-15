#!/usr/bin/env python3
"""💾 file_id версии ролика «с треком» → бот (actions.php, kind songa, подпись токеном) → студия покажет «💾 С треком».
   python3 songa.py <ответ sendVideo.json>; env: JOB, CB, TG_TOKEN. Нет задания или адреса — молча выходим."""
import hashlib, hmac, json, os, sys, time, urllib.request

job, cb, tok = os.environ.get('JOB', ''), os.environ.get('CB', ''), os.environ.get('TG_TOKEN', '').strip()
if not job.isdigit() or not cb.startswith(('https://', 'http://127.0.0.1')) or not tok:
    sys.exit(0)
try:
    v = (json.load(open(sys.argv[1])).get('result') or {}).get('video') or {}
except Exception:
    sys.exit(0)
if not v.get('file_id'):
    sys.exit(0)
body = json.dumps({'job': int(job), 'kind': 'songa', 'ts': int(time.time()), 'fid': v['file_id'], 'size': int(v.get('file_size') or 0)}).encode()
key = hashlib.sha256(('ab-actions|' + tok).encode()).hexdigest().encode()
req = urllib.request.Request(cb, data=body, method='POST', headers={'Content-Type': 'application/json', 'X-AB-Sign': hmac.new(key, body, hashlib.sha256).hexdigest(), 'User-Agent': 'alex-bots-actions'})
try:
    print('сайт (songa):', urllib.request.urlopen(req, timeout=60).status)
except Exception as e:
    print('сайт не принял songa:', type(e).__name__, str(e)[:200])

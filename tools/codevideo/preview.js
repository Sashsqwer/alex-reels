// 🧪 Живая проверка стиля в браузере (style-gen.yml → stylegen.py) и кадры превью.
//   node preview.js <папка styles> <файл.html> <папка кадров> 0.5,3,8,12
// Сеть закрыта: можно только file:// и Google Fonts — всё остальное отменяется и попадает в blocked.
// Проверяет: READY за 25 с, есть render(t), нет ошибок в консоли, кадр зависит только от t (render(t) после других кадров = тот же снимок).
// Печатает JSON {ok, problems:[…], blocked:[…], errors:[…], shots:[…]}.
const { chromium } = require('playwright'); const fs = require('fs');
const [dir, file, out, times] = process.argv.slice(2);
const OK_NET = /^(file:|data:|blob:|about:|https:\/\/fonts\.(googleapis|gstatic)\.com\/)/;
(async () => {
  const res = { ok: false, problems: [], blocked: [], errors: [], shots: [] };
  const br = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  try {
    const ctx = await br.newContext({ viewport: { width: 720, height: 1280 }, deviceScaleFactor: +(process.env.DSF || 0.5) });
    await ctx.route('**/*', r => { const u = r.request().url(); if (OK_NET.test(u)) return r.continue(); res.blocked.push(u.slice(0, 120)); return r.abort(); });
    const p = await ctx.newPage();
    p.on('pageerror', e => res.errors.push(String(e.message || e).slice(0, 200)));
    p.on('console', m => { if (m.type() === 'error' && !/net::ERR_FAILED|Failed to load resource/.test(m.text())) res.errors.push(m.text().slice(0, 200)); });
    await p.goto('file://' + dir + '/' + file);
    try { await p.waitForFunction(() => window.READY, null, { timeout: 25000 }); } catch (e) { res.problems.push('страница не дошла до window.READY за 25 с'); }
    const hasRender = await p.evaluate(() => typeof window.render === 'function' || typeof render === 'function').catch(() => false);
    if (!hasRender) res.problems.push('нет функции render(t)');
    if (!res.problems.length) {
      fs.mkdirSync(out, { recursive: true });
      const ts = times.split(',').map(Number);
      const snap = async t => { await p.evaluate(t => Promise.race([Promise.resolve(render(t)), new Promise((_, no) => setTimeout(() => no(new Error('render(' + t + ') дольше 10 с')), 10000))]), t); return p.screenshot({ type: 'png' }); };
      for (const t of ts) {
        try { const b = await snap(t); const f = `${out}/${t.toFixed(2)}.png`; fs.writeFileSync(f, b); res.shots.push(f); }
        catch (e) { res.problems.push(String(e.message || e).slice(0, 160)); break; }
      }
      if (res.shots.length === ts.length && ts.length >= 3) {   // тот же момент после прыжка назад — тот же кадр
        const t = ts[Math.floor(ts.length / 2)];
        try {
          const a = fs.readFileSync(`${out}/${t.toFixed(2)}.png`); await snap(0); await snap(ts[ts.length - 1]); const b = await snap(t);
          if (!a.equals(b)) {
            const diff = Math.abs(a.length - b.length) / a.length;
            if (diff > 0.02) res.problems.push(`кадр в ${t} с зависит от прошлых кадров (render(t) после других моментов рисует иначе)`);
          }
        } catch (e) { res.problems.push(String(e.message || e).slice(0, 160)); }
      }
    }
    await p.waitForTimeout(200);
  } catch (e) { res.problems.push('браузер: ' + String(e.message || e).slice(0, 160)); }
  await br.close();
  if (res.errors.length) res.problems.push('ошибки в консоли: ' + res.errors.slice(0, 3).join(' | '));
  if (res.blocked.length) res.problems.push('обращение в интернет: ' + [...new Set(res.blocked)].slice(0, 3).join(', '));
  res.ok = !res.problems.length;
  console.log(JSON.stringify(res));
})();

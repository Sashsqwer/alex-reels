// Запись кадров сцены.
//   node rec.js <папка> 120                 — чистовик: 120 к/с (по 4 подкадра на кадр ролика → размытие в движении)
//   node rec.js <папка> 60                  — чистовик WebGL-стиля (🧊 Объём): кадр ~1 с, 60 к/с — вдвое быстрее, размытие из 2 подкадров (fps.txt → склейка)
//   node rec.js <папка> times 1.0,2.5       — превью отдельных моментов
// Переменные: SCENE=файл.html (по умолчанию scene.html), FR=папка кадров, T=длина в секундах,
//   PART=k/n — снять только k-ю часть из n (для параллельного рендера на нескольких машинах),
//   DSF=1.5 — масштаб (1.5 → 1080×1920; черновик: 0.75 → 540×960), PAGES=4 — вкладок параллельно,
//   MIX=mix.json — 🧪 свой микс (song.py пишет его рядом с song.js): части ролика разными стилями
//     {segs:[{scene, hash, from, to}], cuts:[{b, tr}]} — каждый кадр снимается со стиля своей части (hash — #o={настройки части}),
//     переходы (вспышка, глитч, затемнение — styles/mixfx.js) накладываются прямо на кадр. PART делит все кадры ролика, как без микса.
const { chromium } = require('playwright'); const fs = require('fs');
const O = process.argv[2], mode = process.argv[3];
const FR = process.env.FR || 'fr', DSF = +(process.env.DSF || 1.5), PAGES = +(process.env.PAGES || 4);
const MIX = process.env.MIX ? JSON.parse(fs.readFileSync(process.env.MIX, 'utf8')) : null;
const MX = MIX ? require(__dirname + '/styles/mixfx.js') : null;
// переход на кадре: слой поверх (вне body) + filter/transform у body; без перехода — всё снимается
const fxApply = fx => {
  let d = document.getElementById('__mixfx');
  if (!d) { d = document.createElement('div'); d.id = '__mixfx'; d.style.cssText = 'position:fixed;left:0;top:0;width:720px;height:1280px;pointer-events:none;z-index:2147483647;opacity:0'; document.documentElement.appendChild(d); }
  d.style.background = fx ? fx.bg : 'none'; d.style.opacity = fx ? fx.a : 0; d.style.mixBlendMode = fx ? fx.blend : 'normal';
  document.body.style.filter = fx && fx.f ? fx.f : ''; document.body.style.transform = fx && fx.tf ? fx.tf : '';
};
// 🧊 стили с WebGL (Three.js, styles/three.min.js — стиль 20 «Объём»): на машине без видеокарты Chromium рисует WebGL программно (SwiftShader) —
//   флаги включают его явно (новые Chromium без --enable-unsafe-swiftshader могут отказать в WebGL); остальным стилям флаги не нужны
const isGL = f => { try { return /three\.min\.js|getContext\(\s*['"]webgl/.test(fs.readFileSync(O + '/' + f, 'utf8')); } catch (e) { return false; } };
const GL = (MIX ? MIX.segs.map(s => s.scene) : [process.env.SCENE || 'scene.html']).some(isGL);
const GL_ARGS = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
(async () => {
  const br = await chromium.launch({ args: ['--allow-file-access-from-files', ...(GL ? GL_ARGS : [])] });   // ASCII-стиль читает пиксели кадров клипа (canvas getImageData) — с file:// иначе «заражённый» canvas
  const mk = async (scene, hash) => {
    const ctx = await br.newContext({ viewport: { width: 720, height: 1280 }, deviceScaleFactor: DSF });
    // NO_NET=1 (стиль по чужому ролику, stylegen.py): только свои файлы и Google Fonts — стилю некуда ничего отправить
    if (process.env.NO_NET === '1') await ctx.route('**/*', r => /^(file:|data:|blob:|https:\/\/fonts\.(googleapis|gstatic)\.com\/)/.test(r.request().url()) ? r.continue() : r.abort());
    const p = await ctx.newPage();
    await p.goto('file://' + O + '/' + (scene || process.env.SCENE || 'scene.html') + (hash || ''));
    await p.waitForFunction(() => window.READY); await p.waitForTimeout(300); return p;
  };
  const segAt = t => { let s = MIX.segs[0]; for (const x of MIX.segs) if (t >= x.from - 1e-6) s = x; return s; };
  const shot = async (p, t, path, q) => {
    await p.evaluate(t => render(t), t);
    if (MIX) await p.evaluate(fxApply, MX.at(MIX.cuts, t));
    await p.screenshot({ path, type: 'jpeg', quality: q });
  };
  if (mode === 'times') {
    fs.mkdirSync(`${O}/${FR}_pv`, { recursive: true });
    const open = new Map();
    for (const t of process.argv[4].split(',').map(Number)) {
      const sg = MIX ? segAt(t) : null, key = sg ? sg.scene + sg.hash : '';
      if (!open.has(key)) open.set(key, await mk(sg && sg.scene, sg && sg.hash));
      await shot(open.get(key), t, `${O}/${FR}_pv/${t.toFixed(2)}.jpg`, 85);
    }
    await br.close(); return;
  }
  const fps = +mode, T = +(process.env.T || (MIX && MIX.dur) || 31), N = Math.round(T * fps);
  let a = 0, b = N;
  if (process.env.PART) { const [k, n] = process.env.PART.split('/').map(Number); a = Math.floor(N * k / n); b = Math.floor(N * (k + 1) / n); }
  fs.mkdirSync(`${O}/${FR}`, { recursive: true });
  if (fps !== 30 && fps !== 120) fs.writeFileSync(`${O}/${FR}/fps.txt`, String(fps));   // склейка (mix.py stitch) узнаёт частоту чистовика: 60 — WebGL-стиль
  const q = DSF < 1 ? 85 : 97, name = i => `${O}/${FR}/${String(i).padStart(5, '0')}.jpg`;
  // части по кадрам: [round(from·fps), round(to·fps)), последняя — до конца; в каждой — свои вкладки
  const parts = MIX ? MIX.segs.map((s, k) => ({ s, a: k ? Math.round(s.from * fps) : 0, b: k === MIX.segs.length - 1 ? N : Math.round(MIX.segs[k + 1].from * fps) })) : [{ s: null, a: 0, b: N }];
  for (const pt of parts) {
    const fa = Math.max(a, pt.a), fb = Math.min(b, pt.b); if (fa >= fb) continue;
    const pages = await Promise.all([...Array(Math.min(PAGES, fb - fa))].map(() => mk(pt.s && pt.s.scene, pt.s && pt.s.hash)));
    await Promise.all(pages.map(async (p, j) => { for (let i = fa + j; i < fb; i += pages.length) await shot(p, i / fps, name(i), q); }));
    await Promise.all(pages.map(p => p.context().close()));
  }
  await br.close();
})();

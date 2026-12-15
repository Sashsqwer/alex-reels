// node blender/export.js <папка стилей> <стиль.html> <scene.json> — выгрузка сцены стиля 20 (window.__export) для Blender
// Фото фактуры (клип p00) кладётся рядом: <scene.json>.photo — путь к jpg (нет клипа — пусто, Blender берёт процедурную кору).
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
const [dir, style, out] = process.argv.slice(2);
(async () => {
  const br = await chromium.launch({ args: ['--allow-file-access-from-files', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await (await br.newContext({ viewport: { width: 720, height: 1280 }, deviceScaleFactor: 0.25 })).newPage();
  p.on('pageerror', e => console.log('ошибка страницы:', String(e)));
  await p.goto('file://' + path.resolve(dir, style)); await p.waitForFunction(() => window.READY, null, { timeout: 120000 });
  const d = await p.evaluate(() => window.__export(30));
  const px = await p.evaluate(() => (window.CLIPS_PX || []).find(c => c && c.d && !c.intro));
  d.photo = px ? path.resolve(dir, 'clips', px.d, '0001.jpg') : '';
  fs.writeFileSync(out, JSON.stringify(d)); console.log('сцена:', d.chars.length, 'символов,', d.frames.length, 'кадров, фото:', d.photo || 'нет');
  await br.close();
})();

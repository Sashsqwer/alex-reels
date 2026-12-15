// Набор клипов (Mixkit, режутся по clips-shots.txt в clips/sNN/%04d.jpg) и подбор клипа под строку песни по словам.
window.CLIPS = [
  { d: 's00', n: 90, tags: ['baby', 'ты', 'тебя', 'она', 'девочк', 'взгляд', 'красив', 'тип', 'type', 'глаз'] },
  { d: 's01', n: 70, tags: ['сидит', 'машин', 'тачк', 'салон', 'рядом', 'везу', 'еду'] },
  { d: 's02', n: 25, tags: ['go', 'гони', 'быстр', 'газ', 'скорост', 'бег', 'лет'] },
  { d: 's13', n: 90, tags: ['жар', 'огон', 'гор', 'пыл', 'любов', 'страст', 'горяч', 'fire'] },
  { d: 's04', n: 96, tags: ['слов', 'мысл', 'дума', 'трудно', 'спать', 'сон', 'один', 'правил', 'надоел', 'грусть'] },
  { d: 's05', n: 24, tags: ['неон', 'город', 'улиц', 'свет'] },
  { d: 's06', n: 25, tags: ['танц', 'двиг', 'my', 'тело', 'музык'] },
  { d: 's07', n: 25, tags: ['огни', 'фонар', 'блик'] },
  { d: 's08', n: 34, tags: ['я', 'мне', 'меня', 'сердц'] },
  { d: 's09', n: 66, tags: ['ночь', 'ноч', 'темн', 'всю'] },
  { d: 's10', n: 100, tags: ['дорог', 'boy', 'трасс', 'путь', 'вокзал', 'билет', 'бензин', 'уезж'] },
  { d: 's11', n: 75, tags: ['город', 'мир', 'весь', 'высот', 'москв', 'район', 'меньше'] },
  { d: 's12', n: 70, tags: ['конец', 'всё', 'прощ'] }
];
// 🎞 Pixabay (song-reel.yml, tools/codevideo/pixabay.py): клип под каждую строку песни — window.CLIPS_PX = [{d:'p00', n:кадров, line:номер, text:строка, tags:[…]}]
// приходит в song.js; нет ключа или ничего не нашлось — только набор Mixkit выше. Детектор (рамки tracks.js) берёт только Mixkit.
if (Array.isArray(window.CLIPS_PX)) window.CLIPS_PX.forEach(c => { if (c && c.d && c.n >= 1) CLIPS.push({ d: c.d, n: c.n, tags: (c.tags || []).map(String), px: c }); });
// clipFor(строка, номер) → имя папки; сначала клип Pixabay именно этой строки, иначе по словам; повторов подряд избегаем
// 🎲 (seed в заказе) — другие клипы и порядок: к счёту по словам — случайная добавка, без совпадений — перемешанный набор. opt.mk — только Mixkit (детектору нужны рамки tracks.js)
window.clipFor = (function () {
  const used = {};
  const VR = window.U && U.VAR ? U.rng(4242) : null;
  const norm = s => String(s).toLowerCase().replace(/\s+/g, ' ').trim();
  return function (text, i, opt) {
    const t = String(text).toLowerCase(), mk = !!(opt && opt.mk);
    const LIST = mk ? CLIPS.filter(c => !c.px) : CLIPS;
    const own = mk ? [] : CLIPS.filter(c => c.px && c.px.text && t.startsWith(norm(c.px.text)));   // строка (или «строка + номер куска» на припеве)
    if (own.length) { own.sort((a, b) => (used[a.d] || 0) - (used[b.d] || 0)); used[own[0].d] = (used[own[0].d] || 0) + 1; return own[0].d; }
    let best = null, bs = 0;
    for (const c of LIST) {
      let s = 0;
      for (const g of c.tags) if (t.includes(g)) s += g.length;
      s -= (used[c.d] || 0) * 3;
      if (VR) s += VR() * 6;
      if (s > bs) { bs = s; best = c; }
    }
    if (!best) { let free = LIST.filter(c => !used[c.d]); if (!free.length) free = LIST; if (VR) free = U.shuffle(free, 4243 + i); best = free[i % free.length]; }
    used[best.d] = (used[best.d] || 0) + 1;
    return best.d;
  };
})();
window.NFOF = d => (CLIPS.find(c => c.d === d) || { n: 60 }).n;
// кадр клипа: туда-обратно, чтобы длинная строка не «замирала»
// превью в Mini App (window.CLIP_FPS = 15): кадры через один — только нечётные номера 0001, 0003, … (tools/codevideo/miniapp-build.sh)
window.clipFrame = (d, sec) => { const n = NFOF(d); const k = Math.floor(sec * 30); const p = k % (2 * n - 2 || 1); const f = (p < n ? p : 2 * n - 2 - p) + 1; return window.CLIP_FPS === 15 ? Math.min(f - (f + 1) % 2, n - (n + 1) % 2) : f; };
// 🖼 фото по строке (Pixabay, для фото-стилей): window.PHOTOS_PX = [{line, src}] в song.js → photoFor(номер строки) → 'clips/pimg/03.jpg' или null
window.photoFor = i => { const a = window.PHOTOS_PX || []; const own = a.find(p => p.line === i); return own ? own.src : (a.length ? a[i % a.length].src : null); };

// Общее для стилей: песня (window.SONG из song.js), время, слова, мелкие помощники.
// SONG = {title, artist, dur, lines:[{t, e, text}]} — t/e в секундах от начала ролика.
(function () {
  const DEMO = {   // демо-песня — свои строки (без чужих текстов)
    title: 'кора и код', artist: 'demo', dur: 23,
    lines: [
      { t: 0.22, e: 2.7, text: 'Я пишу тебе код на коре (о)' },
      { t: 2.85, e: 5.3, text: 'Каждая строчка горит до утра (go)' },
      { t: 5.54, e: 8.0, text: 'Тёплая ночь и немного огня (yeah)' },
      { t: 8.28, e: 10.9, text: 'Мне не хватает простых слов (yeah)' },
      { t: 11.21, e: 13.7, text: 'Код на коре (yeah), м, код на коре' },
      { t: 13.88, e: 15.7, text: 'Каждая строчка горит до утра (код на коре)' },
      { t: 15.85, e: 18.8, text: 'Код на коре, м, слышишь, код на коре' },
      { t: 19.2, e: 21.3, text: 'Мне не хватает простых слов, код на коре' }
    ]
  };
  const S = window.SONG && window.SONG.lines && window.SONG.lines.length ? window.SONG : DEMO;
  S.dur = S.dur || (S.lines[S.lines.length - 1].e + 1.7);
  S.lines.forEach((l, i) => { l.i = i; if (!(l.e > l.t)) l.e = (S.lines[i + 1] ? S.lines[i + 1].t - 0.15 : l.t + 2.5); });
  window.SONG = S;
  const U = {};
  U.ease = x => x <= 0 ? 0 : x >= 1 ? 1 : (1 - Math.cos(Math.PI * x)) / 2;
  U.clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  U.lerp = (a, b, u) => a + (b - a) * u;
  U.hash = i => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  U.esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
  U.typ = (s, t0, t1, t) => t < t0 ? '' : s.slice(0, Math.floor(U.clamp((t - t0) / Math.max(0.05, t1 - t0)) * s.length + 1e-6));
  // текущая строка (последняя начавшаяся)
  U.lineAt = t => { let r = null; for (const l of S.lines) if (t >= l.t - 0.02) r = l; return r; };
  U.words = s => String(s).replace(/\([^)]*\)/g, ' ').split(/[\s,.!?;:«»"…—–-]+/).filter(Boolean);
  U.paren = s => (String(s).match(/\(([^)]*)\)/) || [])[1] || '';
  U.clean = s => String(s).replace(/\s*\([^)]*\)/g, '').replace(/\s+/g, ' ').replace(/[,\s]+$/, '').trim();
  U.longest = s => U.words(s).slice().sort((a, b) => b.length - a.length)[0] || '';
  U.camel = ws => ws.map((w, i) => i ? w.charAt(0).toUpperCase() + w.slice(1) : w.toLowerCase()).join('');
  // повтор (припев): строка, похожая на одну из прежних
  U.isRepeat = l => S.lines.some(o => o.i < l.i && U.clean(o.text).toLowerCase().slice(0, 12) === U.clean(l.text).toLowerCase().slice(0, 12));
  U.title = S.title || ''; U.artist = S.artist || '';
  // 🎲 зерно песни (название + исполнитель): у каждой песни свой вариант стиля. U.rng(соль) — свой поток случайных чисел, U.pick(массив, соль)
  let seed = 0; for (const ch of U.title + U.artist) seed = (seed * 31 + ch.charCodeAt(0)) >>> 0;
  U.SEED = seed || 7;
  // 🎛 настройки заказа (студия → song.js: SONG.opts): {seed, fx, pal, cam, pace, …}. Стиль объявляет их в <script type="application/json" id="style-opts">.
  // Нет настроек (старые заказы) — всё как раньше. seed — «🎲 другой вариант»: заменяет зерно песни, всё перемешивается заново.
  const O = S.opts && typeof S.opts === 'object' && !Array.isArray(S.opts) ? S.opts : {};
  U.OPT = O;
  if (+O.seed > 0) U.SEED = (Math.floor(+O.seed) >>> 0) || 7;
  // U.opt('fx', 'mix') — значение настройки или по умолчанию ('auto' и пусто = по умолчанию); U.on('tun') — переключатель (по умолчанию включён)
  U.opt = (k, def) => O[k] !== undefined && O[k] !== null && O[k] !== '' && O[k] !== 'auto' ? String(O[k]) : def;
  U.on = (k, def = true) => { const v = U.opt(k, null); return v === null ? def : !(v === '0' || v === 'off' || v === 'false'); };
  // темп/сила эффектов: calm 0.6 · norm 1 · wild 1.6 — стили умножают на него тряску, глитч, частоту вспышек
  U.PACE = { calm: 0.6, norm: 1, wild: 1.6 }[U.opt('pace', 'norm')] || 1;
  // 🧪 свой микс эффектов (стиль объявляет отдельные эффекты списком «pool» в style-opts): fx='own' + fxs — свой набор,
  // fxl — по строкам {номер строки: [эффект | 'none' | 'auto', слово]} (слово — номер в U.words(text), -1 — как задумано стилем),
  // fxc — что на припеве (U.isRepeat): 'auto' как задумано стилем · 'same' как все строки · 'none' без эффекта · имя эффекта
  U.FXS = Array.isArray(O.fxs) ? O.fxs.map(String) : [];
  U.fxLine = i => { const v = O.fxl && typeof O.fxl === 'object' ? O.fxl[i] : null;   // объект {строка: …} или список (PHP json_encode при строках 0,1,2…)
  return Array.isArray(v) ? { k: String(v[0] || 'auto'), w: Number.isInteger(+v[1]) && +v[1] >= 0 ? +v[1] : -1 } : null; };
  U.fxChorus = () => U.opt('fxc', 'auto');
  U.fxWord = (l, w) => { const ws = U.words(l.text); return w >= 0 && w < ws.length ? ws[w] : ''; };
  // поток случайных чисел по зерну: зерно перемешивается (как в murmur3), иначе у близких зёрен (11, 222, 3333) первые числа почти одинаковые → один и тот же вариант
  const mix32 = x => { x = Math.imul(x ^ (x >>> 16), 0x85ebca6b); x = Math.imul(x ^ (x >>> 13), 0xc2b2ae35); return (x ^ (x >>> 16)) >>> 0; };
  U.rng = (salt = 0) => { let k = mix32((U.SEED ^ Math.imul(salt + 1, 2654435761)) >>> 0); return () => { k = (Math.imul(k, 1664525) + 1013904223) >>> 0; const r = mix32(k); return r / 4294967296; }; };
  U.pick = (a, salt = 0) => a[Math.floor(U.rng(salt)() * a.length)];
  // палитра/вариант на выбор: настройка key = номер в массиве ('0', '1', …) или 'auto' — как раньше по зерну
  // 🎲 у стилей без своих настроек: без 🎲 — ровно как раньше, с 🎲 (seed в заказе) — свой вариант. U.alt(как раньше, варианты, соль) · U.vmix(массив, соль) — перемешать
  U.VAR = +O.seed > 0;
  U.alt = (def, opts, salt = 0) => U.VAR ? U.pick(opts, salt) : def;
  U.vmix = (a, salt = 0) => U.VAR ? U.shuffle(a, salt) : a.slice();
  // U.hash с 🎲 — сдвиг по зерну (раскладки, повороты, номера меняются от варианта)
  if (U.VAR) { const h0 = U.hash, off = (U.SEED % 9973) * 0.731; U.hash = i => h0(i + off); }
  U.choose = (a, key, salt = 0) => { const v = U.opt(key, null); const i = v !== null && /^\d{1,2}$/.test(v) ? +v : -1; return i >= 0 && i < a.length ? a[i] : U.pick(a, salt); };
  U.shuffle = (a, salt = 0) => { const r = U.rng(salt); a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  // время слова внутри строки: слова поровну по длине строки
  U.wordTimes = l => { const ws = U.clean(l.text).split(/\s+/).filter(Boolean); const n = ws.reduce((a, w) => a + w.length + 1, 0) || 1; let acc = 0;
    return ws.map(w => { const t0 = l.t + (l.e - l.t) * acc / n; acc += w.length + 1; return { w, t: t0, e: l.t + (l.e - l.t) * acc / n }; }); };
  // шрифты для canvas: document.fonts.ready их не грузит, пока нет текста в DOM
  U.fonts = list => Promise.all(list.map(f => document.fonts.load(f, 'АБВгде abc 0123').catch(() => {}))).then(() => document.fonts.ready);
  // чёткость canvas: в превью студии (Mini App) song.js ставит DPR_MAX=1 — кадр там ~200 px шириной, а canvas 720×1280 при DPR 3 занимал бы ~33 МБ (iPhone закрывал студию)
  U.DPR = Math.min(window.devicePixelRatio || 1, window.DPR_MAX || 8);
  // canvas во весь кадр с чёткостью по DPR
  U.canvas = (id, w = 720, h = 1280) => { const c = document.getElementById(id); c.width = Math.round(w * U.DPR); c.height = Math.round(h * U.DPR); c.style.width = w + 'px'; c.style.height = h + 'px';
    const x = c.getContext('2d'); x.setTransform(U.DPR, 0, 0, U.DPR, 0, 0); return x; };
  // 🇷🇺 перевод строк (line.tr — кладёт сервер, если владелец включил «Перевод»): U.tr(i). Стиль рисует сам — window.TR_OWN = true;
  // иначе common.js сам добавляет субтитр внизу кадра (мельче, под безопасной зоной) и обновляет его после каждого render(t) — кадр по-прежнему зависит только от t
  U.tr = i => String(((S.lines || [])[i] || {}).tr || '');
  U.HAS_TR = (S.lines || []).some(l => l && l.tr);
  if (U.HAS_TR) {
    const trAt = t => { const L = S.lines; let k = -1; for (let i = 0; i < L.length; i++) if (t >= L[i].t - 0.1) k = i; if (k < 0) return null; const nx = L[k + 1] ? L[k + 1].t - 0.1 : L[k].e + 1.2; return t < nx && L[k].tr ? { k, a: Math.min(U.clamp((t - L[k].t + 0.1) / 0.25), U.clamp((nx - t) / 0.2)) } : null; };
    const draw = t => {
      if (window.TR_OWN) return;
      let d = document.getElementById('__tr');
      if (!d) { d = document.createElement('div'); d.id = '__tr'; d.style.cssText = 'position:fixed;left:60px;right:60px;bottom:250px;z-index:2147483000;text-align:center;pointer-events:none;font:600 30px/1.3 -apple-system,"Segoe UI",Roboto,Arial,sans-serif;color:rgba(255,255,255,.92)'; document.body.appendChild(d); }
      const x = trAt(t);
      d.innerHTML = x ? '<span style="display:inline-block;padding:8px 18px;border-radius:14px;background:rgba(0,0,0,.55);box-decoration-break:clone">' + U.esc(S.lines[x.k].tr) + '</span>' : '';
      d.style.opacity = x ? x.a : 0;
    };
    const hook = () => { const r0 = window.render; if (typeof r0 !== 'function' || r0.__tr) return false;
      const w = function (t) { const out = r0.apply(this, arguments); if (out && typeof out.then === 'function') return out.then(v => { draw(t); return v; }); draw(t); return out; };
      w.__tr = 1; window.render = w; return true; };
    const iv = setInterval(() => { if (window.READY && hook()) clearInterval(iv); }, 15);
  }
  window.U = U;
})();

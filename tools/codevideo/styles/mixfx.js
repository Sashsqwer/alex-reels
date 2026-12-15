// 🧪 Свой микс: переходы между частями ролика (разные стили по частям). Одна формула — для рендера (rec.js, накладывает поверх кадра)
// и для превью в студии (public/reel/app.js, поверх iframe). Кадр зависит только от t — детерминированно.
//   MIXFX.at(cuts, t) → null | {bg, a, blend, f, tf}: cuts = [{b: секунда стыка, tr: 'cut'|'flash'|'glitch'|'fade'}]
//   bg/a/blend — слой поверх кадра (фон, прозрачность, mix-blend-mode), f/tf — filter/transform самого кадра.
(function (g) {
  const TR = { cut: '✂️ Резкий срез', flash: '⚪ Вспышка', glitch: '📺 Глитч', fade: '⚫ Затемнение' };
  const WIN = { flash: [0.12, 0.3], fade: [0.3, 0.3], glitch: [0.2, 0.22] };   // сколько секунд до и после стыка
  const h = i => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  const cl = x => Math.max(0, Math.min(1, x));
  function at(cuts, t) {
    for (const c of cuts || []) {
      const w = WIN[c.tr]; if (!w) continue;
      const u = t - c.b; if (u < -w[0] || u > w[1]) continue;
      const p = u < 0 ? cl(1 + u / w[0]) : cl(1 - u / w[1]);
      if (c.tr === 'flash') return { bg: '#fff', a: +p.toFixed(3), blend: 'normal', f: '', tf: '' };
      if (c.tr === 'fade') return { bg: '#000', a: +p.toFixed(3), blend: 'normal', f: '', tf: '' };
      // 📺 глитч: полосы инвертируются (difference), кадр дёргается вбок, цвет уезжает
      const k = Math.floor(t * 30), j = p * p, st = [];
      for (let i = 0; i < 7; i++) { const y = Math.round(h(k * 7 + i) * 1280), hh = Math.round(6 + h(k * 5 + i) * 80); st.push(`transparent ${y}px,#fff ${y}px,#fff ${y + hh}px,transparent ${y + hh}px`); }
      return { bg: `linear-gradient(to bottom,${st.join(',')})`, a: +Math.min(1, j * 1.2).toFixed(3), blend: 'difference',
        f: `hue-rotate(${Math.round((h(k + 1) - 0.5) * 220 * j)}deg) saturate(${(1 + 1.6 * j).toFixed(2)}) contrast(${(1 + 0.6 * j).toFixed(2)})`,
        tf: `translateX(${((h(k + 3) - 0.5) * 70 * j).toFixed(1)}px) skewX(${((h(k + 7) - 0.5) * 16 * j).toFixed(1)}deg)` };
    }
    return null;
  }
  // стыки частей по строкам песни: часть k начинается со строки a — стык чуть раньше начала строки (как song.py mix_plan)
  function cutsOf(lines, segs) {
    const out = [];
    for (let k = 1; k < segs.length; k++) { const a = segs[k].a, L = lines[a], P = lines[a - 1]; if (!L || !P) continue;
      out.push({ b: Math.round(Math.max(P.t + 0.3, L.t - 0.2) * 100) / 100, tr: segs[k].tr || 'cut', k }); }
    return out;
  }
  g.MIXFX = { TR, WIN, at, cutsOf };
  if (typeof module !== 'undefined') module.exports = g.MIXFX;
})(typeof window !== 'undefined' ? window : globalThis);

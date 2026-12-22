// The background: a slow picture made of small marks, with quiet space kept around the words.
// <canvas data-field="text|dot|diamond" data-quiet="CSS selector of what must stay readable" data-strength="1"></canvas>
// A plain script, so that a page opened from a folder works too. It draws one still picture when the reader asks for less motion, and stops when it is off screen.
const TEXT = 'skills servers permissions plugins review release discuss plan build verify merge sync apply doctor ';
const FAINT = '.:', LEVELS = 14;                      // the darkest places are points, the rest is words

// A picture fills `out` (cols x rows) with brightness 0..1. `a` and `b` are the size of a cell in units of the shorter side, `t` is seconds.
const each = tone => (out, cols, rows, a, b, t) => { for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) out[j * cols + i] = tone((i + .5) * a, (j + .5) * b, t) };

// Folds: a slow surface, like cloth or land from above, lit from the upper left. It has light and shadow everywhere, so it never empties.
const folds = (() => {
  const R = new Float32Array(4096); let seed = 7; for (let k = 0; k < 4096; k++) { seed = seed * 16807 % 2147483647; R[k] = seed / 2147483647 }
  const at = (x, y, z) => R[(x * 73 + y * 179 + z * 283) & 4095], ease = v => v * v * (3 - 2 * v);
  const noise = (x, y, z) => {
    const X = Math.floor(x), Y = Math.floor(y), Z = Math.floor(z), u = ease(x - X), v = ease(y - Y), w = ease(z - Z);
    const side = k => { const p = at(X, Y, k), q = at(X, Y + 1, k), a = p + (at(X + 1, Y, k) - p) * u; return a + (q + (at(X + 1, Y + 1, k) - q) * u - a) * v };
    const a = side(Z); return a + (side(Z + 1) - a) * w;
  };
  const height = (x, y, t) => {
    const p = noise(x * 1.1, y * 1.1, t * .035), q = noise(x * 1.1 + 9, y * 1.1 + 4, t * .03), X = x * 1.5 + p * 2.6, Y = y * 1.5 + q * 2.6;
    const f = noise(X, Y, t * .045); return (1 - Math.abs(2 * f - 1)) * .62 + noise(X * 2.3, Y * 2.3, t * .06) * .3 + noise(x * 7, y * 7, 3) * .05;
  };
  let h = new Float32Array(0);
  return (out, cols, rows, a, b, t) => {
    const C = cols + 1; if (h.length < C * (rows + 1)) h = new Float32Array(C * (rows + 1));
    for (let j = 0; j <= rows; j++) for (let i = 0; i < C; i++) h[j * C + i] = height(i * a, j * b, t);
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const k = j * C + i, dx = (h[k + 1] - h[k]) / a, dy = (h[k + C] - h[k]) / b, lit = (.62 * dx + .62 * dy + .5) / Math.sqrt(dx * dx + dy * dy + 1);
      out[j * cols + i] = Math.max(.1, Math.min(1, .16 + .95 * Math.max(0, lit) ** 1.5 + .16 * (h[k] - .5)));
    }
  };
})();

// Drift: soft clouds that come and go, with empty space between them.
const drift = (x, y, t) => {
  const a = Math.sin(x * 2.1 + t * .16) + Math.sin((y * 1.7 - x * .6) * 1.9 - t * .12);
  const cx = x + .5 * Math.sin(t * .09), cy = y + .4 * Math.cos(t * .07);
  const b = Math.sin(Math.hypot(cx - .9, cy - .3) * 4.6 - t * .22) + Math.sin(x * 3.3 + Math.sin(y * 2.7 + t * .1) * 1.4);
  const v = (a + b) / 4 + .1 * Math.sin(x * 9 + y * 13) + .07 * Math.sin(x * 23 - y * 17 + t * .3);
  return Math.max(0, Math.min(1, (v - .02) * 1.38));
};

function field(canvas, {tone, picture} = {}) {
  const g = canvas.getContext('2d'), kind = canvas.dataset.field || 'text', paint = picture || each(tone || drift), whole = !tone && !picture && kind === 'text', show = whole ? folds : paint, strength = +(canvas.dataset.strength || 1);
  const cell = kind === 'text' ? [7, 12] : [9, 9], still = matchMedia('(prefers-reduced-motion: reduce)');
  const grain = (i, j) => { const s = Math.sin(i * 127.1 + j * 311.7) * 43758.5453; return s - Math.floor(s) };   // so that edges scatter instead of stopping
  let W = 0, H = 0, D = 1, cols = 0, rows = 0, sheet, quiet, light, near = [0, 0], glow = 0, over = false, seen = true, last = 0, raf = 0;

  function marks() {                                   // every mark, drawn once in each strength
    const n = kind === 'text' ? TEXT.length + FAINT.length : 1; sheet = document.createElement('canvas');
    sheet.width = n * cell[0] * D; sheet.height = LEVELS * cell[1] * D; const c = sheet.getContext('2d'); c.scale(D, D);
    c.font = `400 ${cell[1] - 2}px "Geist Mono", monospace`; c.textBaseline = 'middle'; c.textAlign = 'center';
    c.fillStyle = getComputedStyle(canvas).getPropertyValue('--ink').trim(); for (let l = 0; l < LEVELS; l++) for (let i = 0; i < n; i++) {
      const p = (l + 1) / LEVELS, x = (i + .5) * cell[0], y = (l + .5) * cell[1];
      c.globalAlpha = kind === 'text' ? .1 + .72 * p ** 1.7 : .16 + .7 * p;
      if (kind === 'text') c.fillText((TEXT + FAINT)[i], x, y);
      else if (kind === 'dot') { const r = .5 + 1.5 * p; c.fillRect(x - r, y - r, 2 * r, 2 * r) }
      else { const r = .8 + 3.9 * p; c.beginPath(); c.moveTo(x, y - r); c.lineTo(x + r, y); c.lineTo(x, y + r); c.lineTo(x - r, y); c.fill() }
    }
  }
  function hush() {                                    // 0 on the words, 1 well away from them
    const b = canvas.getBoundingClientRect(); quiet = new Float32Array(cols * rows).fill(1); const sel = canvas.dataset.quiet; if (!sel) return;
    for (const e of (canvas.closest('[data-field-area]') || document).querySelectorAll(sel)) {
      const r = e.getBoundingClientRect(), l = r.left - b.left - 14, t = r.top - b.top - 10, R = r.right - b.left + 14, B = r.bottom - b.top + 10;
      for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
        const x = (i + .5) * cell[0], y = (j + .5) * cell[1], d = Math.hypot(Math.max(l - x, 0, x - R), Math.max(t - y, 0, y - B));
        quiet[j * cols + i] = Math.min(quiet[j * cols + i], Math.min(1, d / 130) ** 1.3) } }
  }
  function draw(now) {
    const t = now / 1000 + 40, m = Math.min(W, H) || 1, [w, h] = cell; show(light, cols, rows, w / m, h / m, t); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, canvas.width, canvas.height);
    glow += ((over ? 1 : 0) - glow) * .08;                // the pointer lifts the marks near it a little, and slowly
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const q = quiet[j * cols + i]; if (q < .03) continue; const x = (i + .5) * w, y = (j + .5) * h;
      let v = light[j * cols + i] * q * strength;
      if (glow > .02) { const d = Math.hypot(x - near[0], y - near[1]); if (d < 170) v = Math.min(1, v + .06 * glow * (1 - d / 170) ** 2 * q) }
      if (v < (whole ? .02 + .16 * grain(i, j) : .05 + .34 * grain(i, j))) continue;
      const l = Math.min(LEVELS - 1, v * LEVELS | 0), n = kind !== 'text' ? 0 : v < .17 ? TEXT.length : v < .24 ? TEXT.length + 1 : (i + j * 37) % TEXT.length;
      g.drawImage(sheet, n * w * D, l * h * D, w * D, h * D, i * w * D, j * h * D, w * D, h * D);
    }
  }
  function size() {
    const r = canvas.getBoundingClientRect(); D = Math.min(2, Math.ceil(devicePixelRatio || 1)); W = r.width; H = r.height; canvas.width = W * D; canvas.height = H * D;
    cols = Math.ceil(W / cell[0]); rows = Math.ceil(H / cell[1]); light = new Float32Array(cols * rows); marks(); hush(); draw(still.matches ? 0 : performance.now());
  }
  const loop = now => { raf = 0; if (now - last > 80) { last = now; draw(now) } go() };
  const go = () => { if (!raf && seen && !document.hidden && !still.matches) raf = requestAnimationFrame(loop) };
  const area = canvas.closest('[data-field-area]') || canvas.parentElement;
  area.addEventListener('pointermove', e => { const r = canvas.getBoundingClientRect(); near = [e.clientX - r.left, e.clientY - r.top]; over = true });
  area.addEventListener('pointerleave', () => { over = false });
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; go() }).observe(canvas);
  new ResizeObserver(size).observe(canvas); document.addEventListener('visibilitychange', go); still.addEventListener('change', () => { size(); go() });
  document.fonts.ready.then(() => { size(); go() });
  canvas.fieldAt = seconds => draw(seconds * 1000);         // one moment of it, for a still picture or a check
}

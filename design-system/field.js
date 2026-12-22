// The background: a slow picture made of small marks, with quiet space kept around the words.
// <canvas data-field="text|dot|diamond" data-quiet="CSS selector of what must stay readable" data-strength="1"></canvas>
// A plain script, so that a page opened from a folder works too. It draws one still picture when the reader asks for less motion, and stops when it is off screen.
const TEXT = 'skills servers permissions plugins review release discuss plan build verify merge sync apply doctor ';
const LEVELS = 10;

// Brightness 0..1 at a place (in units of the shorter side) and time (seconds). Replace it to draw another picture.
const drift = (x, y, t) => {
  const a = Math.sin(x * 2.1 + t * .16) + Math.sin((y * 1.7 - x * .6) * 1.9 - t * .12);
  const cx = x + .5 * Math.sin(t * .09), cy = y + .4 * Math.cos(t * .07);
  const b = Math.sin(Math.hypot(cx - .9, cy - .3) * 4.6 - t * .22) + Math.sin(x * 3.3 + Math.sin(y * 2.7 + t * .1) * 1.4);
  const v = (a + b) / 4 + .1 * Math.sin(x * 9 + y * 13) + .07 * Math.sin(x * 23 - y * 17 + t * .3);
  return Math.max(0, Math.min(1, (v - .02) * 1.38));
};

function field(canvas, {tone = drift} = {}) {
  const g = canvas.getContext('2d'), kind = canvas.dataset.field || 'text', strength = +(canvas.dataset.strength || 1);
  const cell = kind === 'text' ? [8, 13] : [9, 9], still = matchMedia('(prefers-reduced-motion: reduce)');
  const grain = (i, j) => { const s = Math.sin(i * 127.1 + j * 311.7) * 43758.5453; return s - Math.floor(s) };   // so that edges scatter instead of stopping
  let W = 0, H = 0, D = 1, cols = 0, rows = 0, sheet, quiet, near = null, seen = true, last = 0, raf = 0;

  const colours = () => { const s = getComputedStyle(canvas); return [s.getPropertyValue('--ink').trim(), s.getPropertyValue('--live').trim()] };
  function marks() {                                   // every mark, drawn once in each strength and colour
    const n = kind === 'text' ? TEXT.length : 1; sheet = document.createElement('canvas');
    sheet.width = n * cell[0] * D; sheet.height = LEVELS * 2 * cell[1] * D; const c = sheet.getContext('2d'); c.scale(D, D);
    c.font = `400 ${cell[1] - 2}px "Geist Mono", monospace`; c.textBaseline = 'middle'; c.textAlign = 'center';
    colours().forEach((colour, k) => { c.fillStyle = colour; for (let l = 0; l < LEVELS; l++) for (let i = 0; i < n; i++) {
      const p = (l + 1) / LEVELS, x = (i + .5) * cell[0], y = (k * LEVELS + l + .5) * cell[1];
      c.globalAlpha = kind === 'text' ? .07 + .73 * p ** 1.5 : .16 + .7 * p;
      if (kind === 'text') c.fillText(TEXT[i], x, y);
      else if (kind === 'dot') { const r = .5 + 1.5 * p; c.fillRect(x - r, y - r, 2 * r, 2 * r) }
      else { const r = .8 + 3.9 * p; c.beginPath(); c.moveTo(x, y - r); c.lineTo(x + r, y); c.lineTo(x, y + r); c.lineTo(x - r, y); c.fill() }
    } });
  }
  function hush() {                                    // 0 on the words, 1 well away from them
    const b = canvas.getBoundingClientRect(); quiet = new Float32Array(cols * rows).fill(1); const sel = canvas.dataset.quiet; if (!sel) return;
    for (const e of (canvas.closest('[data-field-area]') || document).querySelectorAll(sel)) {
      const r = e.getBoundingClientRect(), l = r.left - b.left - 14, t = r.top - b.top - 10, R = r.right - b.left + 14, B = r.bottom - b.top + 10;
      for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
        const x = (i + .5) * cell[0], y = (j + .5) * cell[1], d = Math.hypot(Math.max(l - x, 0, x - R), Math.max(t - y, 0, y - B));
        quiet[j * cols + i] = Math.min(quiet[j * cols + i], Math.min(1, d / 150) ** 1.4) } }
  }
  function draw(now) {
    const t = now / 1000 + 40, m = Math.min(W, H) || 1, [w, h] = cell; g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, canvas.width, canvas.height);
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const q = quiet[j * cols + i]; if (q < .03) continue; const x = (i + .5) * w, y = (j + .5) * h;
      let v = tone(x / m, y / m, t) * q * strength, live = 0;
      if (near) { const d = Math.hypot(x - near[0], y - near[1]); if (d < 130) { const p = (1 - d / 130) ** 2 * q; v = Math.min(1, v + p * .8); live = p > .12 } }
      if (v < .05 + .34 * grain(i, j)) continue; if (v > .8 + .16 * grain(j, i)) live = 1;
      const l = Math.min(LEVELS - 1, v * LEVELS | 0), n = kind === 'text' ? (i + j * 37) % TEXT.length : 0;
      g.drawImage(sheet, n * w * D, (live * LEVELS + l) * h * D, w * D, h * D, i * w * D, j * h * D, w * D, h * D);
    }
  }
  function size() {
    const r = canvas.getBoundingClientRect(); D = Math.min(2, Math.ceil(devicePixelRatio || 1)); W = r.width; H = r.height; canvas.width = W * D; canvas.height = H * D;
    cols = Math.ceil(W / cell[0]); rows = Math.ceil(H / cell[1]); marks(); hush(); draw(still.matches ? 0 : performance.now());
  }
  const loop = now => { raf = 0; if (now - last > 50) { last = now; draw(now) } go() };
  const go = () => { if (!raf && seen && !document.hidden && !still.matches) raf = requestAnimationFrame(loop) };
  const area = canvas.closest('[data-field-area]') || canvas.parentElement;
  area.addEventListener('pointermove', e => { const r = canvas.getBoundingClientRect(); near = [e.clientX - r.left, e.clientY - r.top] });
  area.addEventListener('pointerleave', () => { near = null });
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; go() }).observe(canvas);
  new ResizeObserver(size).observe(canvas); document.addEventListener('visibilitychange', go); still.addEventListener('change', () => { size(); go() });
  document.fonts.ready.then(() => { size(); go() });
}

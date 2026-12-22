// node tools/check.mjs : opens index.html at three widths, in motion and still, and fails on what a reader would trip over.
import fs from 'fs'; import path from 'path'; import {pathToFileURL} from 'url'; import {open} from './browser.mjs';
const here = path.dirname(path.resolve(process.argv[1])), root = path.join(here, '..'), bad = []; let looked = 0;
const url = pathToFileURL(path.join(root, 'index.html')).href, b = await open();
const lum = c => { const f = c.map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2] };
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + .05) / (y + .05) };
for (const [w, still] of [[1440, false], [820, true], [390, true]]) {
  const p = await b.newPage({viewport: {width: w, height: 900}, reducedMotion: still ? 'reduce' : 'no-preference'});
  p.on('pageerror', e => bad.push(`${w}: ${e}`)); p.on('requestfailed', r => bad.push(`${w}: did not load ${r.url()}`));
  await p.goto(url); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(500);
  const r = await p.evaluate(() => {
    const cv = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
    const rgba = c => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); const d = [...cv.getImageData(0, 0, 1, 1).data]; return [...d.slice(0, 3), d[3] / 255] };
    const over = (f, b) => f.slice(0, 3).map((v, k) => v * f[3] + b[k] * (1 - f[3]));
    const ground = e => { const s = []; for (let n = e; n; n = n.parentElement) { const c = rgba(getComputedStyle(n).backgroundColor); if (c[3]) s.push(c); if (c[3] === 1) break } return s.reverse().reduce((b, c) => over(c, b), [5, 6, 6]) };
    const text = [...document.querySelectorAll('body *')].filter(e => !e.closest('svg,[disabled],.hear,.art') && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && e.getClientRects().length)
      .map(e => { const s = getComputedStyle(e), g = ground(e); return {t: e.textContent.trim().slice(0, 40), g, c: over(rgba(s.color), g), big: parseFloat(s.fontSize) >= 24} });
    const named = [...document.querySelectorAll('button,a,input,[role=img]')].filter(e => !(e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.textContent.trim() || e.closest('label'))).map(e => e.outerHTML.slice(0, 80));
    const ids = [...document.querySelectorAll('[id]')].map(e => e.id), twice = ids.filter((d, k) => ids.indexOf(d) !== k);
    const tall = [...document.querySelectorAll('.row,.wrow,.step,.phead,.job .top,.job .bot,.mod header')].filter(e => e.offsetHeight > 58).map(e => e.textContent.trim().slice(0, 40));
    return {text, named, twice, tall, wide: document.documentElement.scrollWidth - innerWidth, controls: document.querySelectorAll('button,a,input').length};
  });
  looked += r.text.length; if (r.wide > 0) bad.push(`${w}: the page is ${r.wide}px too wide`);
  if (r.text.length < 50) bad.push(`${w}: only ${r.text.length} texts found`);
  for (const t of r.text) { const v = ratio(t.c, t.g); if (v < (t.big ? 3 : 4.5)) bad.push(`${w}: contrast ${v.toFixed(2)} on "${t.t}"`) }
  r.named.forEach(n => bad.push(`${w}: no name for ${n}`)); r.tall.forEach(n => bad.push(`${w}: a row is broken: "${n}"`)); r.twice.forEach(n => bad.push(`${w}: id used twice: ${n}`));
  // the background moves only when motion is welcome, and never sits behind the words
  const f = () => p.evaluate(() => { const c = document.querySelector('canvas[data-field]'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let h = 0, on = 0; for (let k = 3; k < d.length; k += 44) { h = (h * 31 + d[k]) | 0; on += d[k] > 0 } return [h, on] });
  const a = await f(); await p.waitForTimeout(700); const z = await f();
  if (!a[1]) bad.push(`${w}: the background is empty`); if ((a[0] === z[0]) !== still) bad.push(`${w}: the background ${still ? 'moves although motion is off' : 'does not move'}`);
  const behind = await p.evaluate(() => { const c = document.querySelector('canvas[data-field]'), b = c.getBoundingClientRect(), k = c.width / b.width; let n = 0; for (const e of document.querySelectorAll('.words h1,.words p')) { const r = e.getBoundingClientRect(), d = c.getContext('2d').getImageData((r.left - b.left) * k, (r.top - b.top) * k, r.width * k, r.height * k).data; for (let i = 3; i < d.length; i += 4) n += d[i] > 0 } return n });
  if (behind) bad.push(`${w}: the background reaches the words (${behind} pixels)`);
  if (w === 1440) {   // the controls do what they say
    const full = await p.evaluate(() => { const c = document.querySelector('canvas[data-field=text]'), k = c.width / c.getBoundingClientRect().width, X = c.width * .55 | 0, W = c.width - X, H = c.height, s = 24 * k | 0, out = [];
      for (let t = 0; t < 600; t += 20) { c.fieldAt(t); const d = c.getContext('2d').getImageData(X, 0, W, H).data; let n = 0, on = 0; for (let y = 0; y + s <= H; y += s) for (let x = 0; x + s <= W; x += s) { let any = 0; for (let b = y; b < y + s && !any; b += 2) for (let a = x; a < x + s; a++) if (d[(b * W + a) * 4 + 3] > 24) { any = 1; break } n++; on += any } out.push(on / n) } return out });
    if (full.length < 30 || Math.min(...full) < .9) bad.push(`the first screen is ${Math.round(Math.min(...full) * 100)}% full at its emptiest`);
    const q = '.faq button[aria-expanded=false]', el = p.locator(q).first(), t = await el.textContent(); await el.click();
    if (await p.locator('.faq button', {hasText: t}).getAttribute('aria-expanded') !== 'true') bad.push('a question does not open');
    const s = p.locator('.sw').first(), was = await s.getAttribute('aria-checked'); await s.click(); if (await s.getAttribute('aria-checked') === was) bad.push('a switch does not switch');
    const tab = p.locator('[role=tab][aria-selected=true]').first(); await tab.focus(); await p.keyboard.press('ArrowRight'); if (!await p.evaluate(() => document.activeElement.getAttribute('aria-selected') === 'true')) bad.push('tabs do not follow the arrows');
    await p.context().grantPermissions(['clipboard-read', 'clipboard-write']); await p.locator('.cmd button').first().click(); await p.waitForTimeout(150);
    const got = await p.evaluate(() => navigator.clipboard.readText()), want = await p.locator('[data-command]').first().textContent(); if (got !== want) bad.push(`copy gave "${got}"`);
  }
  await p.close();
}
await b.close(); if (!looked) bad.push('looked at nothing');
[...new Set(bad)].forEach(x => console.log('FAIL', x)); console.log(bad.length ? `${new Set(bad).size} problems` : `PASS: ${looked} texts, 3 widths`); process.exit(bad.length ? 1 : 0);

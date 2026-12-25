// ONLY=390 takes one width.
// node tools/same.mjs take URL NAME : pictures of the finished page (?still) at 1440, 820 and 390 wide, and of the running page at fixed moments, in shots/same/NAME.
// node tools/same.mjs compare NAME NAME : how many pixels are different, picture by picture. The page gets a clock of our own, so its moving parts stand at the same moment each time.
import fs from 'fs'; import path from 'path'
import pw from 'playwright-core'

const [what, one, two] = process.argv.slice(2), SIZES = [[1440, 900, 1], [820, 1100, 1], [390, 844, 2]].filter(s => !process.env.ONLY || process.env.ONLY == s[0]), MOMENTS = [100, 2000, 3200, 5000, 7600, 9500, 12000]
const b = await pw.chromium.launch({channel: 'chrome', args: ['--headless=new']})
const clock = () => {
  // until the first __to the time stands still, but short waits and frames go on, so the page can finish its start
  let now = 0, id = 1, begun = false; const jobs = new Map, [frame, wait] = [requestAnimationFrame.bind(window), setTimeout.bind(window)]
  performance.now = () => now
  window.requestAnimationFrame = f => { const k = ++id; jobs.set(k, {at: now + 16, f: () => f(now)}); if (!begun) frame(() => { if (!begun && jobs.delete(k)) f(0) }); return k }; window.cancelAnimationFrame = k => jobs.delete(k)
  window.setTimeout = (f, ms = 0) => { const k = ++id; jobs.set(k, {at: now + Math.max(ms, 1), f}); if (ms <= 50) wait(() => { if (jobs.delete(k)) f() }, ms); return k }; window.clearTimeout = k => jobs.delete(k)
  window.__to = end => { begun = true; while (now < end) { now = Math.min(end, now + 4); for (const [k, j] of [...jobs]) if (j.at <= now && jobs.delete(k)) j.f() }
    // one long step at the end: whatever draws only now and then draws this same moment
    now += 100; for (const [k, j] of [...jobs]) if (j.at <= now && jobs.delete(k)) j.f() }
}
// until everything that slides or fades has arrived
const quiet = async p => { for (let still = 0; still < 4; still = await p.evaluate(() => document.getAnimations().length) ? 0 : still + 1) await p.waitForTimeout(100) }
if (what === 'take') {
  const dir = `shots/same/${two}`; fs.mkdirSync(dir, {recursive: true})
  await Promise.all(SIZES.map(async ([w, h, scale]) => {
    // a window for each: a tab that is behind another one does not draw
    const open = async () => (await b.newContext({viewport: {width: w, height: h}, deviceScaleFactor: scale})).newPage(), ready = async p => { await p.waitForLoadState('load'); await p.evaluate(() => document.fonts.ready); for (let n = 0; !await p.evaluate(() => !document.documentElement.matches('.wait, .first') && ['.plasma', '.pass', '.field', '.big-name canvas', '.orb'].every(s => [...document.querySelectorAll(s)].every(c => !c.clientWidth || c.width !== 300 || c.height !== 150))); n++) { if (n > 200) throw new Error('not everything is drawn'); await new Promise(go => setTimeout(go, 100)) } await p.waitForTimeout(1000) }
    const still = async () => { const p = await open(); p.on('pageerror', e => console.log(w, 'ERROR', e.message))
    await p.goto(one + '?still'); await ready(p)
    // walk through the page, so what waits until it comes near is there too
    const tall = await p.evaluate(() => document.documentElement.scrollHeight); for (let y = 0; y < tall; y += h / 2) { await p.evaluate(y => scrollTo({top: y, behavior: 'instant'}), y); await p.waitForTimeout(60) }
    await p.waitForTimeout(500); await p.evaluate(() => scrollTo({top: 0, behavior: 'instant'})); await p.waitForFunction(() => !document.querySelector('.bar.down')); await p.waitForTimeout(800); await p.screenshot({path: `${dir}/still-${w}.png`, fullPage: true}); await p.close() }
    const run = async () => { const q = await open(); await q.addInitScript(clock); await q.goto(one); await ready(q)
    // on a phone the demo starts below the first screen
    await q.evaluate(() => scrollTo({top: document.querySelector('.stage').getBoundingClientRect().top - 100, behavior: 'instant'})); await q.waitForTimeout(400)
    for (const t of MOMENTS) { await q.evaluate(t => window.__to(t), t); await quiet(q); await q.screenshot({path: `${dir}/demo-${w}-${t}.png`}) }
    for (const [k, place] of ['.core-art', '.end .calm', '.big-name'].entries()) { await q.evaluate(s => document.querySelector(s).scrollIntoView({block: 'center', behavior: 'instant'}), place); await q.waitForTimeout(500); await q.evaluate(t => window.__to(t), 16000 + k * 4000); await quiet(q); await q.screenshot({path: `${dir}/run-${w}-${k + 1}${place.replace(/\W+/g, '-')}.png`}) } }
    await Promise.all([still(), run()])
  }))
} else {
  const p = await b.newPage(); let bad = 0
  for (const f of fs.readdirSync(`shots/same/${one}`)) {
    const [x, y] = [one, two].map(n => fs.readFileSync(`shots/same/${n}/${f}`).toString('base64'))
    const r = await p.evaluate(async l => { const d = []; for (const s of l) { const i = new Image; i.src = 'data:image/png;base64,' + s; await i.decode(); const c = new OffscreenCanvas(i.width, i.height), g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(i, 0, 0); d.push(g.getImageData(0, 0, i.width, i.height)) }
      const [a, b] = d; if (a.width !== b.width || a.height !== b.height) return {size: [a.width, a.height, b.width, b.height]}
      let n = 0, most = 0, top = 1e9, low = -1; for (let k = 0; k < a.data.length; k += 4) { const e = Math.max(Math.abs(a.data[k] - b.data[k]), Math.abs(a.data[k + 1] - b.data[k + 1]), Math.abs(a.data[k + 2] - b.data[k + 2])); if (e) { n++; most = Math.max(most, e); const y = k / 4 / a.width | 0; top = Math.min(top, y); low = Math.max(low, y) } } return {different: n, of: a.width * a.height, ...(n ? {most, rows: [top, low]} : {})} }, [x, y])
    if (r.size || r.different) bad++; console.log(f.padEnd(28), JSON.stringify(r))
  }
  console.log(bad ? `${bad} pictures differ` : 'all the same'); process.exitCode = bad ? 1 : 0
}
await b.close()

// node tools/start-check.mjs [URL] : fails when the start got worse: something of the first screen jumps, it weighs more than 100 kB, it is white before the first picture, that picture comes in parts, a link to a place further down is lost, or the scripts change what the first picture showed.
// Needs the built page: node tools/serve.mjs, which answers on http://localhost:4340/
import fs from 'fs'; import path from 'path'
import pw from 'playwright-core'

const url = process.argv[2] ?? 'http://localhost:4340/', b = await pw.chromium.launch({channel: 'chrome', args: ['--headless=new']})
await Promise.all([[1440, 900], [390, 844]].map(async ([w, h]) => {
  const p = await b.newPage({viewport: {width: w, height: h}, isMobile: w < 700}), s = await p.context().newCDPSession(p), bad = []; let bytes = 0
  p.on('pageerror', e => bad.push(e.message)); await s.send('Network.enable'); s.on('Network.loadingFinished', e => bytes += e.encodedDataLength)
  // the script comes late, so the page has to stand without it
  await p.route('**/*.js', async r => { await new Promise(go => setTimeout(go, 1500)); await r.continue() })
  await p.addInitScript(() => { window.__shift = 0; new PerformanceObserver(l => l.getEntries().forEach(e => __shift += e.value)).observe({type: 'layout-shift', buffered: true}) })
  // while only the first screen is laid out the page has to be as high as it will be, or the scroll bar moves
  await p.addInitScript(() => { window.__high = 0; new MutationObserver(() => { const r = document.documentElement; if (r.matches('.first:not(.wait)')) __high = r.scrollHeight }).observe(document, {subtree: true, attributes: true, attributeFilter: ['class']}) })
  const look = () => p.evaluate(() => JSON.stringify([...document.querySelectorAll('.top *, .stage [data-t], .stage .v u, .rr')].map(e => { const r = e.getBoundingClientRect(); return [e.className.replace?.(/ ?seen/, ''), Math.round(r.top + scrollY), Math.round(r.left), Math.round(r.width), Math.round(r.height), Math.round(getComputedStyle(e).opacity)] })))
  await p.goto(url, {waitUntil: 'commit'}); await p.waitForFunction(() => document.fonts.status === 'loaded' && performance.getEntriesByName('first-contentful-paint').length); const first = JSON.parse(await look())
  await p.waitForFunction(() => document.querySelector('.stage .w'), null, {timeout: 20000}); await p.waitForTimeout(250); const then = JSON.parse(await look())
  const changed = first.filter((e, k) => JSON.stringify(e) !== JSON.stringify(then[k])), shift = await p.evaluate(() => __shift), [early, late] = await p.evaluate(() => [__high, document.documentElement.scrollHeight])
  if (early && Math.abs(early / late - 1) > .03) bad.push(`the page is ${early} high at first and ${late} then: src/components/FirstState.astro keeps the height`)
  if (changed.length) bad.push(`${changed.length} parts change when the scripts arrive, the first: ${changed[0]}`)
  if (shift > .005) bad.push(`it jumps: ${shift.toFixed(4)}`); if (bytes > 100 * 1024) bad.push(`it weighs ${Math.round(bytes / 1024)} kB`)
  console.log(w, bad.length ? bad : `good: ${Math.round(bytes / 1024)} kB, shift ${shift.toFixed(4)}`); if (bad.length) process.exitCode = 1
}).concat([[1440, 900], [390, 844]].map(async ([w, h]) => {
  // the stylesheet comes after 1.2 s and the letters after 1.7 s: until then every picture has to be the plain dark colour, and the next one has to have its title
  const p = await b.newPage({viewport: {width: w, height: h}, isMobile: w < 700}), s = await p.context().newCDPSession(p), film = [], bad = []; let asked
  const late = ms => async r => { await new Promise(go => setTimeout(go, ms)); await r.continue() }
  await p.route('**/*.css', late(1200)); await p.route('**/*.woff2', late(1700)); p.on('request', r => { if (r.isNavigationRequest()) asked = Date.now() })
  s.on('Page.screencastFrame', f => { film.push([f.metadata.timestamp * 1000, f.data]); s.send('Page.screencastFrameAck', {sessionId: f.sessionId}).catch(() => {}) })
  await s.send('Page.startScreencast', {format: 'png'}); await p.goto(url); await p.waitForFunction(() => performance.getEntriesByName('first-contentful-paint').length, null, {timeout: 20000}); await p.waitForTimeout(500); await s.send('Page.stopScreencast')
  const eye = await b.newPage(), seen = await eye.evaluate(film => Promise.all(film.map(async ([t, d]) => {
    const i = new Image; i.src = 'data:image/png;base64,' + d; await i.decode(); const c = new OffscreenCanvas(i.width, i.height), g = c.getContext('2d'); g.drawImage(i, 0, 0)
    const at = (x, y, w, h) => g.getImageData(i.width * x, i.height * y, i.width * w, i.height * h).data, all = at(0, 0, 1, 1), title = at(.2, .15, .6, .2); let plain = true, white = 0
    for (let k = 0; k < all.length; k++) if (k % 4 < 3 && Math.abs(all[k] - all[k % 4]) > 3) { plain = false; break }
    for (let k = 0; k < title.length; k += 4) white += title[k] > 170
    return {t, plain, dark: all[0] < 30, title: white / (title.length / 4) > .01}
  })), film)
  const dark = seen.find(f => f.dark), parts = seen.filter(f => !f.plain && !f.title)
  if (!dark || dark.t - asked > 1000) bad.push(`it is white until ${dark ? Math.round(dark.t - asked) + ' ms' : 'the end'}, though the page is read long before`)
  if (dark && seen.some(f => f.t > dark.t && !f.dark)) bad.push('it turns bright again after the dark')
  if (parts.length) bad.push(`${parts.length} pictures show the page without its title`); if (!seen.some(f => f.title)) bad.push('the title never comes')
  console.log(w, 'start', bad.length ? bad : `good: dark after ${Math.round(dark.t - asked)} ms, then the whole first screen`); if (bad.length) process.exitCode = 1
})).concat((async () => {
  // a link to a place further down, and a reload there: the page may not be hidden so long that the browser gives up looking for it
  const p = await b.newPage({viewport: {width: 1440, height: 900}}), y = async () => { await p.waitForTimeout(1500); return p.evaluate(() => Math.round(scrollY)) }
  await p.goto(url + '#start'); const link = await y(); await p.evaluate(() => scrollTo({top: 2500, behavior: 'instant'})); await p.waitForTimeout(500); await p.goto(url + '?again'); await y(); await p.evaluate(() => scrollTo({top: 2500, behavior: 'instant'})); await p.waitForTimeout(500); await p.reload(); const again = await y()
  const bad = link < 1000 || again !== 2500; console.log('places', bad ? `lost: the link #start ends at ${link}, a reload at 2500 ends at ${again}` : 'good'); if (bad) process.exitCode = 1
})())); await b.close()

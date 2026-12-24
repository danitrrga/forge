// node tools/load.mjs URL NAME [times] : films how the page loads, on a computer and a phone, on a normal and a slow line, with an empty and a full cache.
// dark: the white is gone; text: the title can be read; seen: the plasma can be seen; all read from the film. Numbers (the middle of the loads) go to the screen and to shots/load/NAME.json, a strip of pictures of each case to shots/load/NAME-CASE.png.
import fs from 'fs'; import path from 'path'
import pw from 'playwright-core'

const [url, name, times = 3] = process.argv.slice(2), dir = 'shots/load'; fs.mkdirSync(dir, {recursive: true})
const only = process.env.ONLY, all = {}
const STRIP = [0, 100, 200, 300, 400, 500, 600, 700, 800, 1000, 1200, 1500, 1800, 2100, 2500, 3000]
const watch = () => {
  const w = window.__w = {shift: 0, shifts: [], long: [], lcp: 0, gl: [], play: 0, fonts: 0}
  const see = (type, f) => new PerformanceObserver(l => l.getEntries().forEach(f)).observe({type, buffered: true})
  see('layout-shift', e => { w.shift += e.value; w.shifts.push([Math.round(e.startTime), +e.value.toFixed(4), e.sources.map(s => s.node?.className || s.node?.nodeName).join(' ')]) })
  see('longtask', e => w.long.push([Math.round(e.startTime), Math.round(e.duration)])); see('largest-contentful-paint', e => w.lcp = e.startTime)
  const first = WebGLRenderingContext.prototype.drawArrays, seen = new Set
  WebGLRenderingContext.prototype.drawArrays = function (...a) { if (!seen.has(this)) { seen.add(this); w.gl.push([Math.round(performance.now()), this.canvas.className || 'big-name']) } return first.apply(this, a) }
  document.fonts.addEventListener('loadingdone', () => w.fonts = performance.now())
  new MutationObserver((_, o) => { if (document.querySelector('.stage .w, .stage .seen')) { w.play = performance.now(); o.disconnect() } }).observe(document, {subtree: true, childList: true, attributes: true, attributeFilter: ['class']})
}
// What a person sees, read from the film: when the title is there, and when the plasma at the left edge is there and bright.
const eyes = async film => {
  const p = await b.newPage(); const seen = await p.evaluate(async film => {
    const all = []; for (const [t, d] of film) { const i = new Image; i.src = 'data:image/jpeg;base64,' + d; await i.decode(); const c = new OffscreenCanvas(i.width, i.height), g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(i, 0, 0)
      const at = (x, y, w, h) => g.getImageData(i.width * x, i.height * y, i.width * w, i.height * h).data, a = at(.2, .15, .6, .2), l = at(0, .55, .04, .45); let white = 0, blue = 0
      for (let k = 0; k < a.length; k += 4) white += a[k] > 170; for (let k = 0; k < l.length; k += 4) blue += Math.max(0, l[k + 2] - l[k]); all.push([t, white / (a.length / 4), blue / (l.length / 4), at(.02, .5, .01, .01)[0] < 60]) }
    if (!all.length) return {}; const full = all.at(-1)[2]; return {dark: all.find(f => f[3])?.[0] ?? 0, text: all.find(f => f[1] > .01 && f[1] < .5)?.[0] ?? 0, seen: all.find(f => f[2] > full * .6)?.[0] ?? 0}
  }, film); await p.close(); return seen
}
const middle = l => [...l].sort((a, b) => a - b)[l.length >> 1]
const b = await pw.chromium.launch({channel: 'chrome', args: ['--headless=new']})
for (const [w, h, scale] of [[1440, 900, 1], [390, 844, 2]]) for (const slow of [false, true]) {
  const runs = {empty: [], full: []}, films = {}
  if (only && only !== `${w}-${slow ? 'slow' : 'normal'}`) continue
  for (let n = 0; n < times; n++) {
    const context = await b.newContext({viewport: {width: w, height: h}, deviceScaleFactor: scale, isMobile: w < 700, hasTouch: w < 700})
    for (const cache of ['empty', 'full']) {
      const p = await context.newPage(), s = await context.newCDPSession(p); let bytes = 0; const frames = [], problems = []
      p.on('pageerror', e => problems.push(e.message)); p.on('requestfailed', r => problems.push('MISSING ' + r.url()))
      await p.addInitScript(watch); await s.send('Network.enable'); s.on('Network.loadingFinished', e => bytes += e.encodedDataLength)
      if (slow) { await s.send('Network.emulateNetworkConditions', {offline: false, latency: 150, downloadThroughput: 5e5, uploadThroughput: 5e5}); await s.send('Emulation.setCPUThrottlingRate', {rate: 4}) }
      s.on('Page.screencastFrame', f => { frames.push([f.metadata.timestamp * 1000, f.data]); s.send('Page.screencastFrameAck', {sessionId: f.sessionId}).catch(() => {}) })
      await s.send('Page.startScreencast', {format: 'jpeg', quality: 70, maxWidth: w < 700 ? 390 : 720, maxHeight: 844})
      await p.goto(url, {waitUntil: 'load'}); await p.waitForTimeout(slow ? 3000 : 1500); await s.send('Page.stopScreencast')
      const r = await p.evaluate(() => ({...window.__w, origin: performance.timeOrigin, fcp: performance.getEntriesByName('first-contentful-paint')[0]?.startTime, answer: performance.getEntriesByType('navigation')[0].responseStart, files: performance.getEntriesByType('resource').map(e => [e.name.split('/').pop().slice(0, 30), Math.round(e.startTime), Math.round(e.responseEnd), e.transferSize])}))
      const plasma = r.gl.find(g => g[1] === 'plasma')?.[0] ?? 0
      runs[cache].push({...r, bytes, plasma, problems, done: Math.max(r.lcp, r.fonts, plasma, r.play), blocked: r.long.reduce((a, l) => a + l[1], 0), longest: Math.max(0, ...r.long.map(l => l[1]))})
      const film = frames.map(([t, d]) => [t - r.origin, d]); (films[cache] ??= []).push(film); await p.close(); Object.assign(runs[cache].at(-1), await eyes(film))
    }
    await context.close()
  }
  await Promise.all(['empty', 'full'].map(async cache => {
    const key = `${w}-${slow ? 'slow' : 'normal'}-${cache}`, l = runs[cache], m = f => Math.round(middle(l.map(r => r[f] ?? 0)))
    all[key] = {answer: m('answer'), dark: m('dark'), fcp: m('fcp'), text: m('text'), seen: m('seen'), fonts: m('fonts'), plasma: m('plasma'), play: m('play'), done: m('done'), blocked: m('blocked'), longest: m('longest'), kb: +(middle(l.map(r => r.bytes)) / 1024).toFixed(1), shift: +middle(l.map(r => r.shift)).toFixed(4), ranges: {dark: l.map(r => Math.round(r.dark)), fcp: l.map(r => Math.round(r.fcp)), text: l.map(r => Math.round(r.text)), seen: l.map(r => Math.round(r.seen))}, last: l.at(-1)}
    const {last, ranges, ...show} = all[key]; console.log(key, JSON.stringify(show), 'fcp', ranges.fcp.join('/'), 'text', ranges.text.join('/'), 'plasma seen', ranges.seen.join('/'), 'dark', ranges.dark.join('/'), last.problems.length ? last.problems : '')
    const at = slow ? STRIP.map(t => t * 1.4) : STRIP, film = films[cache][l.findIndex(r => Math.round(r.seen ?? 0) === m('seen'))], p = await b.newPage({viewport: {width: 1640, height: 100}})
    await p.setContent(`<body style="margin:0;background:#444;color:#fff;font:14px sans-serif;display:grid;grid-template-columns:repeat(${w < 700 ? 8 : 4},1fr);gap:6px">` + at.map(t => { const f = film.filter(f => f[0] <= t).at(-1); return `<div>${Math.round(t)} ms<div style="aspect-ratio:${w}/${h};background:#a33">${f ? `<img style="width:100%;display:block" src="data:image/jpeg;base64,${f[1]}">` : 'nothing yet'}</div></div>` }).join(''))
    await p.screenshot({path: `${dir}/${name}-${key}.png`, fullPage: true}); await p.close()
  }))
}
fs.writeFileSync(`${dir}/${name}${only ? '-' + only : ''}.json`, JSON.stringify(all, null, 1)); await b.close()

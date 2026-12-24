// node tools/first.mjs CASE TIMES NAME=URL NAME=URL ... : is the first picture the finished first screen? CASE is 1440-slow, 1440-normal, 390-slow or 390-normal. The builds take turns.
// Films each load and counts the frames after the first picture in which something changed that is not the slow movement of the plasma or the demo. That has to be 0; the last build named decides if this fails.
// The browser has drawn pages before, as a visitor's has, but each visitor gets a formula with a line of its own, or the graphics card would still know the plasma from the visit before.
import fs from 'fs'; import path from 'path'
import pw from 'playwright-core'

const open = () => pw.chromium.launch({channel: 'chrome', args: ['--headless=new']}), wait = ms => new Promise(go => setTimeout(go, ms))
const [kase, times, ...builds] = process.argv.slice(2), [w, line] = kase.split('-'), phone = +w < 700, slow = line === 'slow', dir = 'shots/first'; fs.mkdirSync(dir, {recursive: true})
const eyes = await open(), eye = await eyes.newPage(), all = {}
// Runs in a page: each frame as the mean colour of blocks of 8 x 8, compared with the frame before and with the last one.
const read = async ([film, where, wide]) => {
  const B = 8, frames = []; let W, H
  for (const [t, d] of film) { const i = new Image; i.src = 'data:image/jpeg;base64,' + d; await i.decode(); W = wide / B | 0; H = i.height / i.width * wide / B | 0; const cv = new OffscreenCanvas(W, H), g = cv.getContext('2d', {willReadFrequently: true}); g.imageSmoothingQuality = 'high'; g.drawImage(i, 0, 0, W, H); frames.push({t, d: g.getImageData(0, 0, W, H).data}) }
  const inside = (l, x, y, grow = 0) => l.some(r => x * B + B > r[0] - grow && x * B < r[0] + r[2] + grow && y * B + B > r[1] - grow && y * B < r[1] + r[3] + grow)
  const within = (l, x, y) => l.some(r => x * B >= r[0] + 2 && x * B + B <= r[0] + r[2] - 2 && y * B >= r[1] + 2 && y * B + B <= r[1] + r[3] - 2) // not on the edge, where the plasma is seen beside it
  // what each block belongs to: 1 moves slowly (the plasmas), 2 the popup, where the demo starts at second 1, 0 everything else
  const kind = []; for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) kind.push(inside(where.small, x, y) || !inside(where.words, x, y, 4) && !within(where.window, x, y) && inside(where.plasma, x, y) ? 1 : inside(where.popup, x, y, 4) ? 2 : 0)
  const plain = f => { for (let k = 0; k < f.d.length; k++) if (k % 4 < 3 && Math.abs(f.d[k] - f.d[k % 4]) > 4) return false; return true }
  const apart = (a, b) => { const most = [0, 0, 0], many = [0, 0, 0]; for (let k = 0; k < kind.length; k++) { const e = Math.max(...[0, 1, 2].map(n => Math.abs(a.d[k * 4 + n] - b.d[k * 4 + n]))), q = kind[k]; most[q] = Math.max(most[q], e); if (e > 7) { many[q]++; if (!q) (window.__at ??= new Map).set((k % W) * B + ',' + (k / W | 0) * B, 1 + (window.__at.get((k % W) * B + ',' + (k / W | 0) * B) ?? 0)) } } return {most, many} }
  const glow = f => { let s = 0; for (let k = 0; k < kind.length; k++) if (kind[k] === 1) s += Math.max(0, f.d[k * 4 + 2] - f.d[k * 4]); return s }
  const dark = frames.find(f => f.d[0] < 60), at = frames.findIndex(f => f.d[0] < 60 && !plain(f)); if (at < 0) return {}
  const first = frames[at], seen = frames.slice(at).filter(f => f.t < first.t + 2500), last = seen.at(-1), full = glow(last)
  // how much the plasma moves from frame to frame when nothing else happens
  const calm = Math.max(12, ...seen.slice(1).filter((f, k) => f.t > first.t + 1500).map((f, k, l) => k ? apart(f, l[k - 1]).most[1] : 0))
  const changes = []; for (let k = 1; k < seen.length; k++) { const f = seen[k], r = apart(f, seen[k - 1]), why = []; if (r.many[0]) why.push(`page ${r.many[0]}`); if (r.most[1] > calm * 1.6) why.push(`plasma ${r.most[1]}/${calm}`); if (glow(seen[k - 1]) < full * .8) why.push('plasma still coming'); if (r.many[2] && f.t < first.t + 850) why.push(`popup ${r.many[2]}`); if (why.length) changes.push([Math.round(f.t), why.join(' ')]) }
  // a slow fade has no single large step, so the first picture is held against the last one too
  const off = apart(first, last); return {dark: dark.t, first: first.t, plasma: seen.find(f => glow(f) > full * .8).t, done: changes.at(-1)?.[0] ?? first.t, changes, frames: seen.length, missing: off.many[0], glow: +(glow(first) / full).toFixed(2)}
}
const middle = l => [...l].sort((a, b) => a - b)[l.length >> 1]
const b = await open()
for (let n = -1; n < +times; n++) for (const build of n % 2 ? builds : [...builds].reverse()) {
  const [name, url] = build.split(/=(.*)/), x = await b.newContext({viewport: phone ? {width: 390, height: 844} : {width: 1440, height: 900}, deviceScaleFactor: phone ? 2 : 1, isMobile: phone, hasTouch: phone})
  await x.addInitScript(own => { const f = WebGLRenderingContext.prototype.shaderSource; WebGLRenderingContext.prototype.shaderSource = function (shader, text) { return f.call(this, shader, `${text}\nfloat own${own}(){return ${own}.;}\n`) } }, Math.floor(Math.random() * 1e6))
  for (const visit of ['first', 'second']) {
    const p = await x.newPage(), s = await x.newCDPSession(p), film = [], errors = []; p.on('pageerror', e => errors.push(e.message)); await s.send('Network.enable')
    if (slow) { await s.send('Network.emulateNetworkConditions', {offline: false, latency: 150, downloadThroughput: 5e5, uploadThroughput: 5e5}); await s.send('Emulation.setCPUThrottlingRate', {rate: 4}) }
    s.on('Page.screencastFrame', f => { film.push([f.metadata.timestamp * 1000, f.data]); s.send('Page.screencastFrameAck', {sessionId: f.sessionId}).catch(() => {}) })
    await s.send('Page.startScreencast', {format: 'jpeg', quality: 85, maxWidth: phone ? 390 : 1440, maxHeight: 900})
    await p.goto(url, {waitUntil: 'commit'}); await p.waitForFunction(() => performance.getEntriesByName('first-contentful-paint').length); await wait(2700); await s.send('Page.stopScreencast')
    const [origin, where] = await p.evaluate(() => { const boxes = q => [...document.querySelectorAll(q)].map(e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height] }).filter(r => r[2]); return [performance.timeOrigin, {plasma: boxes('.hero'), small: boxes('.stage .blue canvas'), words: boxes('.top > *, .bar .in > *'), window: boxes('.app, .pop'), popup: boxes('.pop')}] })
    await p.close(); if (n < 0) continue; const r = await eye.evaluate(read, [film.map(([t, d]) => [t - origin, d]).filter(f => f[0] > 0), where, phone ? 390 : 1440]); r.errors = errors; r.film = film.map(([t, d]) => [t - origin, d]); ((all[name] ??= {})[visit] ??= []).push(r)
  }
  await x.close()
}
await b.close()
for (const visit of ['first', 'second']) for (const [name, v] of Object.entries(all)) { const l = v[visit], m = k => Math.round(middle(l.map(r => r[k] ?? 9999)))
  console.log(kase, visit.padEnd(6), name.padEnd(5), `dark ${m('dark')} first picture ${m('first')} (${l.map(r => Math.round(r.first)).join('/')}) plasma ${m('plasma')} (${l.map(r => Math.round(r.plasma)).join('/')}) finished ${m('done')}  frames that change it ${l.map(r => r.changes?.length).join('/')}  blocks missing in the first ${l.map(r => r.missing).join('/')}  glow ${l.map(r => r.glow).join('/')}  frames ${l.map(r => r.frames).join('/')}`, l.flatMap(r => r.errors).join())
  const odd = l.filter(r => r.changes?.length); if (odd.length && process.env.WHY) console.log('   ', odd.map(r => JSON.stringify(r.changes.slice(0, 8))).join('\n    '))
  fs.writeFileSync(`${dir}/${name}-${kase}-${visit}.json`, JSON.stringify(l)) }
if (process.env.WHY) console.log(JSON.stringify(await eye.evaluate(() => [...(window.__at ?? [])].sort((a, b) => b[1] - a[1]).slice(0, 70).map(x => x.join(' x')))))
if (Object.entries(all).pop()[1].first.concat(Object.entries(all).pop()[1].second).some(r => r.changes?.length !== 0 || r.missing || r.glow < .8)) process.exitCode = 1
await eyes.close()

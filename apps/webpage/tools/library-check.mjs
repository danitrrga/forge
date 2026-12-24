// node tools/library-check.mjs [--shots DIR] : opens every part of /library in Chrome, wide and on a phone, dark and light, and fails on what a reader would trip over.
// It starts the site itself. URL=http://localhost:4321 takes one that runs. --break NAME breaks that check on purpose, --break all tries each: a check that stays quiet is no check.
import fs from 'fs'; import path from 'path'
import {parts} from '../src/library/parts.ts'
import pw from 'playwright-core'
const args = process.argv.slice(2), option = n => { const k = args.indexOf(n); return k < 0 ? undefined : args[k + 1] }
const shots = option('--shots'), breaks = option('--break')
let server
let url = process.env.URL
if (!url) { const {dev} = await import('astro'); server = await dev({root: process.cwd(), logLevel: 'error', server: {port: 4377}}); url = `http://localhost:${server.address.port}` }
const b = await pw.chromium.launch({channel: 'chrome', args: ['--headless=new']})

// what is broken on purpose, in the page, before the check looks
const harm = {
  contrast: () => document.body.insertAdjacentHTML('beforeend', '<p style="color:#444">too dark to read</p>'),
  names: () => document.body.insertAdjacentHTML('beforeend', '<button type="button"></button>'),
  ids: () => document.body.insertAdjacentHTML('beforeend', '<i id="docs-said"></i>'),
  overflow: () => document.body.insertAdjacentHTML('beforeend', '<div style="width:3000px;height:1px"></div>'),
  touch: () => document.head.insertAdjacentHTML('beforeend', '<style>.type button,.menu-button{min-height:20px!important;height:20px!important;padding:0!important}</style>'),
  motion: () => document.head.insertAdjacentHTML('beforeend', '<style>.type button,.rail a,.turn a{transition:color 1s!important}</style>'),
  corners: () => document.body.insertAdjacentHTML('beforeend', '<div class="code" style="border-radius:8px">round</div>'),
  controls: () => addEventListener('click', e => { e.stopImmediatePropagation(); e.preventDefault() }, true),
}
const lum = c => { const f = c.map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2] }
const ratio = (x, y) => { const [p, q] = [lum(x), lum(y)].sort((m, n) => n - m); return (p + .05) / (q + .05) }
const look = () => {
  const cv = document.createElement('canvas').getContext('2d', {willReadFrequently: true})
  const rgba = c => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); const d = [...cv.getImageData(0, 0, 1, 1).data]; return [...d.slice(0, 3), d[3] / 255] }
  const over = (f, g) => f.slice(0, 3).map((v, k) => v * f[3] + g[k] * (1 - f[3])), page = rgba(getComputedStyle(document.documentElement).getPropertyValue('--ground'))
  const ground = e => { const s = []; for (let n = e; n; n = n.parentElement) { const c = rgba(getComputedStyle(n).backgroundColor); if (c[3]) s.push(c); if (c[3] === 1) break } return s.reverse().reduce((g, c) => over(c, g), page) }
  const seen = e => e.checkVisibility({visibilityProperty: true}), what = e => e.outerHTML.slice(0, 90)
  const text = [...document.querySelectorAll('body *')].filter(e => !e.closest('svg,[disabled],.hear,astro-dev-toolbar,script,style') && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && seen(e)).map(e => { const s = getComputedStyle(e), g = ground(e); return {t: e.textContent.trim().slice(0, 40), g, c: over(rgba(s.color), g), big: parseFloat(s.fontSize) >= 24} })
  const controls = [...document.querySelectorAll('button,a[href],input,summary')].filter(seen), ids = [...document.querySelectorAll('[id]')].map(e => e.id), W = document.documentElement.clientWidth
  const inLine = e => e.matches('p a, li:not(.rail li, .search li) a, td a, .contents a')
  return {text, controls: controls.length, wide: document.documentElement.scrollWidth - W,
    named: controls.filter(e => !(e.getAttribute('aria-label') || e.textContent.trim())).map(what), twice: ids.filter((d, k) => ids.indexOf(d) !== k),
    small: controls.filter(e => { const r = e.getBoundingClientRect(); return r.width && !inLine(e) && !e.matches('input,.skip,.logo') && (r.height < 40 || r.width < 40) }).map(e => `${Math.round(e.getBoundingClientRect().width)}x${Math.round(e.getBoundingClientRect().height)} ${what(e)}`),
    moving: [...document.querySelectorAll('body *')].filter(e => { const s = getComputedStyle(e); return s.animationName !== 'none' || s.transitionDuration.split(',').some(t => parseFloat(t)) }).map(what),
    round: [...document.querySelectorAll('body *')].filter(e => parseFloat(getComputedStyle(e).borderTopLeftRadius) && !e.closest('kbd,svg')).map(what)}
}
const open = async (id, {width = 1440, light = false, state = '', still = true, harmed} = {}) => {
  const phone = width < 700, c = await b.newContext({viewport: {width, height: phone ? 844 : 1000}, hasTouch: phone, isMobile: phone, reducedMotion: still ? 'reduce' : 'no-preference', permissions: ['clipboard-read', 'clipboard-write']}), p = await c.newPage(); p.setDefaultTimeout(20000); p.errors = []
  p.on('pageerror', e => p.errors.push(e.message)); p.on('response', r => r.status() >= 400 && p.errors.push(`${r.url()} is missing`))
  await p.goto(`${url}/library/${id}?${new URLSearchParams({...(state && {state}), ...(light && {light: ''})})}`); await p.waitForFunction(() => 'ready' in document.documentElement.dataset); await p.evaluate(() => document.fonts.ready.then(() => {}))
  if (harmed) await p.evaluate(harm[harmed]); await p.waitForTimeout(60); return p
}
/** Every part in this width, and what is wrong with it: {check, what}. */
const looks = async (some, harmed) => {
  const bad = [], jobs = some.flatMap(part => (part.states ?? ['']).flatMap(state => [[1440, false], [390, false], [390, true]].map(([width, light]) => ({part, state, width, light})))); let texts = 0
  const work = async () => { for (let job; job = jobs.shift();) {
    const {part, state, width, light} = job, p = await open(part.id, {width, light, state, harmed}), r = await p.evaluate(look), at = `${part.id}${state && ` ${state}`} at ${width}${light ? ' light' : ''}`, say = (check, what) => bad.push({check, what: `${at}: ${what}`}); texts += r.text.length
    if (r.text.length < 2) say('empty', 'the part shows nothing'); p.errors.forEach(e => say('errors', e))
    for (const t of r.text) { const v = ratio(t.c, t.g); if (v < (t.big ? 3 : 4.5)) say('contrast', `contrast ${v.toFixed(2)} on "${t.t}"`) }
    r.named.forEach(n => say('names', `no name for ${n}`)); r.twice.forEach(n => say('ids', `id used twice: ${n}`)); if (r.wide > 0) say('overflow', `${r.wide} pixels too wide`)
    if (width < 700) r.small.forEach(n => say('touch', `too small for a finger: ${n}`)); r.moving.forEach(n => say('motion', `moves although motion is off: ${n}`)); r.round.forEach(n => say('corners', `not square: ${n}`))
    if (shots) { fs.mkdirSync(shots, {recursive: true}); await p.screenshot({path: path.join(shots, `${part.id}${state && `-${state}`}-${width === 390 ? 'phone' : 'wide'}${light ? '-light' : ''}.png`), fullPage: !part.window}) }
    await p.context().close()
  } }
  await Promise.all(Array.from({length: 6}, work)); return {bad, texts}
}
/** The controls do what they say, by keyboard. */
const works = async harmed => {
  const bad = [], check = (ok, what) => { if (!ok) bad.push({check: 'controls', what}) }, clip = p => p.evaluate(() => navigator.clipboard.readText()).then(t => t.replaceAll('\r', '')), on = (p, s) => p.evaluate(x => document.activeElement?.matches(x) ?? false, s)
  const jobs = {
    async copy() { for (const [id, want] of [['command', 'plasma doctor'], ['chat', '/apex:discuss a customer can keep a delivery address'], ['warning', 'git branch -D apex/v1-01-customer-address']]) { const p = await open(id, {harmed}); await p.locator('[data-copy] button').first().focus(); await p.keyboard.press('Enter'); await p.waitForTimeout(150); const got = await clip(p).catch(() => ''); check(got === want, `${id}: the copy button gives "${got}"`); check(await p.locator('#docs-said').textContent() === 'Copied', `${id}: "Copied" is not spoken`) }
      const p = await open('heading', {harmed}); await p.locator('#rest a').focus(); await p.keyboard.press('Enter'); await p.waitForTimeout(150); check((await clip(p).catch(() => '')).endsWith('#rest'), 'the link to a heading does not copy its address'); check(await p.locator('#rest a').evaluate(e => getComputedStyle(e).opacity) === '1', 'the link to a heading is not seen when it has the focus')
      const q = await open('heading', {width: 390, harmed}); check(!await q.locator('#rest a').isVisible(), 'on a phone a sign stands behind every heading') },
    async systems() { const p = await open('systems', {harmed}), chosen = () => p.locator('[role=tab][aria-selected=true]').getAttribute('value'), shown = () => p.locator('[data-system]:visible').getAttribute('data-system'); const was = await chosen(); check(was === await shown(), 'the chosen tab is not the one that shows'); await p.locator('[role=tab][aria-selected=true]').focus(); await p.keyboard.press('ArrowRight'); const now = await chosen(); check(now !== was && now === await shown() && await on(p, '[aria-selected=true]'), 'the arrows do not move the tabs'); await p.locator(`[role=tab][value=${was}]`).click(); check(await chosen() === was, 'a click does not choose a tab'); await p.locator(`[role=tab][value=${now}]`).click(); await p.reload(); await p.waitForTimeout(200); check(await chosen() === now, 'the choice of the system is forgotten') },
    async 'long lines'() { const p = await open('file', {width: 390, harmed}), wide = s => p.locator(s).evaluateAll(e => e.map(x => x.scrollWidth > x.clientWidth)); check((await wide('pre:has(.language-markdown)')).join() === 'false', 'a Markdown file does not wrap'); check((await wide('pre:has(.language-json)')).every(Boolean), 'JSON wraps') },
    async menu() { const p = await open('menu', {width: 390, harmed}), shown = () => p.locator('#docs-menu').isVisible(); check(!await shown(), 'the menu is open from the start'); await p.locator('.menu-button').focus(); await p.keyboard.press('Enter'); check(await shown(), 'the menu does not open'); await p.keyboard.press('Escape'); check(!await shown() && await on(p, '.menu-button'), 'Escape does not close the menu and go back to its button') },
    async search() { const p = await open('search', {harmed}), rows = p.locator('[data-results] a'); await p.keyboard.press('Control+k'); await rows.first().waitFor(); await p.keyboard.type("plasma config: project 'shop' keeps every global skill (it has no skills_keep list)"); check((await rows.first().textContent()).startsWith('Turning off one skill fails'), 'a pasted error with another name is not found'); await p.locator('#docs-search input').fill('zzzz'); check(/^Nothing found/.test(await p.locator('#docs-search [role=status]').textContent()), 'nothing says that nothing was found'); await p.locator('#docs-search [data-close]').click(); check(!await p.locator('#docs-search').isVisible(), 'the search does not close') },
    async table() { const p = await open('table', {width: 390, harmed}), t = p.locator('.across'); check(await t.evaluate(e => e.tabIndex === 0 && e.dataset.more === 'end'), 'a table that scrolls cannot be reached, or does not show that it goes on'); await t.evaluate(e => { e.scrollLeft = 1e4 }); await p.waitForTimeout(100); check(await t.evaluate(e => e.dataset.more === 'start' && Math.abs(e.querySelector('tbody th').getBoundingClientRect().left - e.getBoundingClientRect().left) < 1), 'the first column does not stay')
      const w = await open('table', {harmed}); await w.evaluate(() => scrollTo(0, 3000)); await w.waitForTimeout(100); check(await w.locator('.long thead').evaluate(e => Math.abs(e.querySelector('th').getBoundingClientRect().top - 72) < 2), 'the head of a long table does not stay in view') },
  }
  await Promise.all(Object.entries(jobs).map(([name, job]) => job().catch(e => bad.push({check: 'controls', what: `${name}: ${e.message.split('\n')[0]}`})))); return bad
}
let failed
if (breaks) {
  const some = parts.filter(p => ['command', 'menu'].includes(p.id)), quiet = []
  for (const name of breaks === 'all' ? Object.keys(harm) : [breaks]) { const found = (name === 'controls' ? await works(name) : (await looks(some, name)).bad).filter(x => x.check === name); console.log(found.length ? 'FAILS as it should' : 'STAYS QUIET', name, found[0]?.what ?? ''); if (!found.length) quiet.push(name) }
  failed = quiet.length
} else {
  const [{bad, texts}, broken] = await Promise.all([looks(parts), works()]), all = [...new Set([...bad, ...broken].map(x => `${x.check}: ${x.what}`))]
  // the published site must not have the page
  if (fs.existsSync('dist') && (fs.existsSync('dist/library') || fs.existsSync('dist/library.html'))) all.push('build: dist has the library page')
  all.forEach(x => console.log('FAIL', x)); console.log(all.length ? `${all.length} problems` : `PASS: ${parts.length} parts, ${texts} texts, dark and light, wide and phone; all controls work`); failed = all.length
}
await b.close(); await server?.stop(); process.exit(failed ? 1 : 0)

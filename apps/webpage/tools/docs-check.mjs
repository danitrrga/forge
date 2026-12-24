// node tools/docs-check.mjs [dist] [--page ID] [--shots DIR] : checks the docs of a built site in Chrome, and takes pictures of one page.
import fs from 'fs'; import http from 'http'; import path from 'path'
import {pathToFileURL} from 'url'
import pw from 'playwright-core'
const args = process.argv.slice(2), option = name => { const k = args.indexOf(name); return k < 0 ? undefined : args.splice(k, 2)[1] }
const shots = option('--shots'), wanted = option('--page'), root = args[0] ?? 'dist'


const faults = [], notes = new Set(), check = (ok, what) => { if (!ok) faults.push(what); return ok }
const read = file => fs.readFileSync(path.join(root, file), 'utf8')
const ids = fs.readdirSync(path.join(root, 'docs'), {withFileTypes: true}).filter(d => d.isDirectory()).map(d => d.name)
const {default: site} = await import(pathToFileURL(path.resolve('src/site.ts')).href) // the site of the folder it runs in
const order = site.menu.flatMap(g => g.pages).filter(id => ids.includes(id))
if (!order.length) { console.log(`${root}: no page is written yet, nothing to check`); process.exit(1) }

// every inner link leads to a file, and to a place in it
const html = new Map(), page = file => html.get(file) ?? html.set(file, fs.existsSync(path.join(root, file)) ? read(file) : '').get(file)
const unwritten = site.menu.flatMap(g => g.pages).filter(id => !ids.includes(id)).map(id => `/docs/${id}/`)
const leads = (from, href) => {
  if (/^(https?:|mailto:)/.test(href)) return
  const {pathname, hash} = new URL(href, 'http://x' + from), file = pathname.endsWith('/') ? pathname + 'index.html' : pathname
  if (unwritten.includes(pathname) && process.env.DOCS_COMPLETE !== '1') return notes.add(`${from}: ${pathname} is not written yet`)
  if (check(fs.existsSync(path.join(root, file)), `${from}: ${href} leads nowhere`) && hash) check(page(file).includes(`id="${decodeURIComponent(hash.slice(1))}"`), `${from}: ${href} has no such place`)
}
for (const id of ids) for (const [, href] of page(`/docs/${id}/index.html`).matchAll(/<(?:a|link)\b[^>]*? href="([^"]*)"/g)) leads(`/docs/${id}/`, href.replaceAll('&amp;', '&'))
for (const id of ids) check(!page(`/docs/${id}/index.html`).includes('<ol start='), `${id}: a block between two steps is not indented, so the list of steps falls apart`)
// what a chat shows for a shared link: every page names the picture of its site, and it is in the build; a site without one names none
const picture = site.picture && site.url + site.picture.src
check(!picture || fs.existsSync(path.join(root, site.picture.src)), `${picture} is not in the build`)
for (const file of ['docs/index.html', ...ids.map(id => `docs/${id}/index.html`)]) check(page('/' + file).match(/property="og:image" content="([^"]*)"/)?.[1] === picture, `${file}: the picture for a shared link is ${picture ? 'missing' : 'not of this site'}`)
// what a search engine needs: each page in the sitemap under its own address, with a title and a description that no other page has
const listed = [...read('sitemap.xml').matchAll(/<loc>([^<]*)<\/loc>/g)].map(m => m[1]), said = new Map()
check(listed.join() === [...(site.front ? ['/'] : []), ...order.map(id => `/docs/${id}/`)].map(x => site.url + x).join(), 'the sitemap does not have the pages of the menu'); check(read('robots.txt').includes(`${site.url}/sitemap.xml`), 'robots.txt does not name the sitemap')
for (const id of order) for (const what of [/<title>([^<]*)</, /name="description" content="([^"]*)"/]) { const text = page(`/docs/${id}/index.html`).match(what)?.[1]; check(text && !said.has(text), `${id}: its title or description is missing or the same as on ${said.get(text)}`); said.set(text, id) }
if (site.front) check(['Docs<', 'Read the docs<', 'Get started<'].every(x => page('/index.html').includes(`href="/docs/">${x}`)), 'the front page does not lead to the docs')
for (const {href} of JSON.parse(read('docs/search.json'))) leads('/docs/search.json', href)

const types = {html: 'text/html', css: 'text/css', js: 'text/javascript', json: 'application/json', md: 'text/markdown', webp: 'image/webp', woff2: 'font/woff2', png: 'image/png'}
const server = http.createServer((q, a) => { const top = path.resolve(root); let f = path.join(top, decodeURIComponent(new URL(q.url, 'http://x').pathname)); if (!f.startsWith(top + path.sep)) return a.writeHead(404).end(); if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, 'index.html'); if (!fs.existsSync(f)) return a.writeHead(404).end(); a.writeHead(200, {'Content-Type': types[path.extname(f).slice(1)] ?? 'application/octet-stream'}); fs.createReadStream(f).pipe(a) })
await new Promise(done => server.listen(0, '127.0.0.1', done))
const url = `http://127.0.0.1:${server.address().port}`
const b = await pw.chromium.launch({channel: 'chrome', args: ['--headless=new', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']}) // a machine without a graphics card draws the band too
// a small CI machine draws in software and runs every job at once, so the wait is long
const patience = 20000
const open = async (width, id, more = {}) => {
  const c = await b.newContext({viewport: {width, height: width < 700 ? 844 : 1000}, permissions: ['clipboard-read', 'clipboard-write'], ...more}), p = await c.newPage(); p.setDefaultTimeout(patience)
  p.on('pageerror', e => faults.push(`${p.url()} at ${width}: ${e.message}`)); p.on('response', r => { if (r.status() >= 400) faults.push(`${p.url()} at ${width}: ${r.url()} is missing`) })
  await p.goto(`${url}/docs/${id ? id + '/' : ''}`); if (more.javaScriptEnabled !== false) await p.evaluate(() => document.fonts.ready.then(() => {})); return p
}
const focused = (p, what) => p.evaluate(s => document.activeElement?.matches(s) ?? false, what)
/** Press Tab until the element has the focus; each stop on the way must show it. */
const tabTo = async (p, what, most = 400) => {
  for (let k = 0; k < most; k++) {
    await p.keyboard.press('Tab')
    const [here, seen, name] = await p.evaluate(s => { const e = document.activeElement, o = getComputedStyle(e); return [e.matches(s), e === document.body || (o.outlineStyle !== 'none' && parseFloat(o.outlineWidth) > 0) || (e.matches('input') && getComputedStyle(e.parentElement).borderTopColor === o.color), e.outerHTML.slice(0, 80)] }, what)
    check(seen, `the focus is not seen on ${name}`)
    if (here) return true
  }
  return check(false, `Tab never reaches ${what}`)
}
// which page it is; the address says /docs/ on every one
const at = async p => { check(new URL(p.url()).pathname + new URL(p.url()).hash === '/docs/', `the address shows ${p.url()}`); return p.evaluate(() => history.state?.page) }
const go = async p => { await Promise.all([p.waitForNavigation(), p.keyboard.press('Enter')]) }

// the page to try things on: with a copy button and the most headings, not the last one
const count = (id, what) => page(`/docs/${id}/index.html`).split(what).length
const tried = wanted ?? [...order].filter(id => count(id, ' data-copy>') > 1).sort((x, y) => count(y, '<h2') - count(x, '<h2'))[0] ?? order[0]
const jobs = {
  async 'sideways scroll'() {
    await Promise.all([320, 390, 820, 1440].map(async w => { const p = await open(w, order[0]); for (const id of order) { await p.goto(`${url}/docs/${id}/`); const over = await p.evaluate(() => { const e = document.documentElement; scrollTo(9999, 0); return Math.max(scrollX, e.scrollWidth - e.clientWidth) }); check(over <= 0, `${id} at ${w}: ${over} pixels too wide`) } }))
  },
  async 'skip link and menu'() {
    const p = await open(1440, tried); await p.keyboard.press('Tab'); check(await focused(p, 'a[href="#docs-main"]'), 'the skip link is not the first stop'); await p.keyboard.press('Enter'); check(await focused(p, '#docs-main'), 'the skip link does not lead to the text'); await at(p)
    check(await p.locator('#docs-menu [aria-current=page]').evaluateAll(e => e.map(x => x.pathname).join()) === `/docs/${tried}/`, 'the menu does not mark the current page')
    check((await p.locator('#docs-menu .rail:not(.elsewhere) a').evaluateAll(e => e.map(x => x.pathname.split('/')[2]).join())) === order.join(), 'the menu is not in the order of the list')
    const other = order.find(id => id !== tried); if (other) { await p.goto(`${url}/docs/${tried}/`); await tabTo(p, `#docs-menu a[href="/docs/${other}/"]`); await go(p); check(await at(p) === `/docs/${other}/`, 'a link of the menu does not lead to its page') }
  },
  async 'menu on a phone'() {
    const p = await open(390, tried), shown = () => p.locator('#docs-menu').isVisible(); check(!await shown(), 'the menu is open from the start')
    await tabTo(p, '[popovertarget=docs-menu]'); await p.keyboard.press('Enter'); check(await shown(), 'Enter does not open the menu'); await tabTo(p, '#docs-menu a', 1); await p.keyboard.press('Escape'); check(!await shown(), 'Escape does not close the menu'); check(await focused(p, '[popovertarget=docs-menu]'), 'the focus does not come back to the menu button')
  },
  async search() {
    const p = await open(1440, tried), dialog = p.locator('#docs-search'), rows = p.locator('#docs-search [data-results] a')
    const part = JSON.parse(read('docs/search.json')).find(x => x.heading && x.href.includes(tried))
    await tabTo(p, '[data-search]'); await p.keyboard.press('/'); check(await dialog.isVisible(), '/ does not open the search'); check(await p.locator('#docs-search input').inputValue() === '', 'the / that opens the search is typed into it')
    await p.keyboard.type('a/b'); check(await p.locator('#docs-search input').inputValue() === 'a/b', 'the search steals a typed /'); await p.keyboard.press('Escape'); check(!await dialog.isVisible(), 'Escape does not close the search'); check(await focused(p, '[data-search]'), 'the focus does not come back to the search button')
    for (const [what, words] of [['title', part.title], ['heading', part.heading], ['text', part.text.split(' ').slice(0, 6).join(' ')]]) { await p.keyboard.press('/'); await p.keyboard.type(words); const hrefs = await rows.first().waitFor().then(() => rows.evaluateAll(e => e.map(x => x.getAttribute('href'))), () => []); check(hrefs.some(h => h.startsWith(`/docs/${tried}/`)), `the search does not find a ${what}: ${words}`); await p.keyboard.press('Escape') }
    await p.keyboard.press('/'); await p.keyboard.type(part.heading); await rows.first().waitFor(); await p.keyboard.press('ArrowDown'); const href = await p.evaluate(() => document.activeElement.getAttribute('href')); check(href, 'the arrow does not reach a result'); await p.keyboard.press('Enter'); await p.waitForFunction(h => { const [page, place] = h.split('#'); return window.docs?.page === page && (!place || document.getElementById(place).getBoundingClientRect().top < innerHeight) }, href).catch(() => check(false, 'Enter does not open a result')); check(!await dialog.isVisible(), 'the search stays open after a choice')
  },
  async copy() {
    if (!page(`/docs/${tried}/index.html`).includes(' data-copy>')) return
    const p = await open(1440, tried); await tabTo(p, '[data-copy] button'); const code = await p.evaluate(() => document.activeElement.parentElement.querySelector('code').textContent.trimEnd()); await p.keyboard.press('Enter'); await p.waitForTimeout(150)
    check((await p.evaluate(() => navigator.clipboard.readText())).replaceAll('\r', '') === code, 'the copy button does not copy the block'); check(await p.locator('#docs-said').textContent() === 'Copied', '"Copied" is not spoken')
    for (const id of order) { await p.goto(`${url}/docs/${id}/`); const wrong = await p.locator('[data-text] pre').evaluateAll(e => e.filter(x => (!/language-text$/.test(x.firstElementChild.className) || /^\/[a-z][\w-]*(:[\w-]+)?(\s|$)/.test(x.textContent) || !!x.parentElement.querySelector(':scope > .head')) !== !!x.parentElement.querySelector(':scope > button')).length); check(!wrong, `${id}: ${wrong} blocks with a copy button too many or too few`) }
  },
  async 'previous and next'() {
    if (order.length < 2) return
    const p = await open(1440, order[0]); check(!await p.locator('a[rel=prev]').count(), 'the first page has a previous one')
    for (const id of order.slice(1)) { await p.locator(`main a[href$=".md"]`).focus(); await tabTo(p, 'a[rel=next]', 2); await go(p); const now = await at(p); check(now === `/docs/${id}/`, `next leads to ${now}, not to ${id}`) }
    check(!await p.locator('a[rel=next]').count(), 'the last page has a next one'); await tabTo(p, 'a[rel=prev]', 900); await go(p); check(await at(p) === `/docs/${order.at(-2)}/`, 'previous does not lead back')
  },
  async 'the address'() {
    if (order.length < 3) return
    const p = await open(1440, order[1]), is = (id, when) => p.waitForFunction(h => window.docs?.page === h && location.href.endsWith('/docs/'), `/docs/${id}/`, {timeout: patience}).catch(async () => check(false, `${when}: ${p.url()} shows ${await p.evaluate(() => window.docs?.page)}, not ${id}`))
    await is(order[1], 'a page opened by its own address'); await p.evaluate(() => scrollTo(0, 300)); await p.reload(); await is(order[1], 'after a reload'); await p.waitForFunction(() => scrollY > 250, null, {timeout: 3000}).catch(() => check(false, 'a reload loses the place on the page'))
    await p.locator(`#docs-menu a[href="/docs/${order[2]}/"]`).click(); await is(order[2], 'after a click'); await p.goBack(); await is(order[1], 'after the way back'); await p.goForward(); await is(order[2], 'after the way forward')
    const place = await p.locator('[data-text] h2').last().getAttribute('id'); await p.goto(`${url}/docs/${order[2]}/#${place}`); await is(order[2], 'with a place'); await p.waitForFunction(h => { const y = document.getElementById(h).getBoundingClientRect().top; return y >= 0 && y < innerHeight }, place, {timeout: patience}).catch(() => check(false, 'a link to a heading does not lead to it'))
  },
  async 'on this page'() {
    const p = await open(1440, tried), hash = e => e.map(x => decodeURIComponent(x.hash.slice(1))).join()
    const marks = (id, when) => p.waitForFunction(want => [...document.querySelectorAll('[data-on-page] [aria-current]')].filter(x => x.checkVisibility()).map(x => decodeURIComponent(x.hash.slice(1))).join() === want, id, {timeout: patience}).catch(async () => check(false, `"On this page" marks "${await p.locator('[data-on-page] [aria-current]:visible').evaluateAll(hash)}", not "${id}", ${when}`))
    const all = await p.locator('[data-text] :is(h2, h3)').evaluateAll(e => e.map(x => x.id)); if (!all.length) return
    check(await p.locator('[data-on-page] a:visible').evaluateAll(hash) === all.join(), '"On this page" does not have the headings of the page'); await marks('', 'at the top')
    for (const id of all.filter((_, k) => k % Math.ceil(all.length / 12) === 0)) { const end = await p.evaluate(h => { document.getElementById(h).scrollIntoView({block: 'start'}); return scrollY + innerHeight >= document.documentElement.scrollHeight - 2 }, id); if (end) break; await marks(id, 'at that heading') }
    await p.evaluate(() => scrollTo(0, 1e7)); await marks(all.at(-1), 'at the end')
    const near = all.at(-2); if (near) { await p.locator(`[data-on-page] a[href="#${near}"]:visible`).focus(); await p.keyboard.press('Enter'); await marks(near, 'after its link') }
  },
  async footer() {
    for (const id of ['', tried + '/']) { const p = await open(1440, tried); await p.goto(`${url}/docs/${id}`); const foot = p.locator('footer.foot-end'), hrefs = await foot.locator('a').evaluateAll(e => e.map(x => x.getAttribute('href')))
      const inner = hrefs.filter(h => h.startsWith('/')); check(inner.length && inner.every(h => order.includes(h.split('/')[2])), `the footer of /docs/${id} links to a page that is not there: ${inner}`); for (const h of [site.repo, `${site.repo}/issues`, site.other.href]) check(hrefs.includes(h), `the footer has no link to ${h}`)
      check(await p.locator('#docs-main').evaluate(m => m.getBoundingClientRect().bottom <= (document.querySelector('.band') ?? document.querySelector('.foot-end')).getBoundingClientRect().top), 'the footer stands behind the text'); const band = p.locator('canvas.band'); check(await band.count() === (site.band ? 1 : 0), 'the band is not as the site says')
      if (await band.count()) { check(await band.evaluate(c => c.width) === 300, 'the band is made before anybody comes near it'); await p.evaluate(() => scrollTo(0, 1e7)); await p.waitForFunction(() => document.querySelector('canvas.band').width > 1000).catch(() => check(false, 'the band is not drawn')); check(await p.evaluate(() => document.querySelector('.band').getBoundingClientRect().bottom <= document.querySelector('.foot-end').getBoundingClientRect().top), 'the links stand on the band') } }
  },
  async 'first page'() {
    const p = await open(1440, ''); check(await p.locator('h1').textContent() === (await p.locator('#docs-menu [aria-current=page]').textContent()), '/docs/ is not the first page'); check(await p.locator('link[rel=canonical]').getAttribute('href') === `${site.url}/docs/${order[0]}/`, '/docs/ does not name the address of the first page')
  },
  async 'without scripts'() {
    const p = await open(390, tried, {javaScriptEnabled: false}); check(await p.locator('[data-text]').isVisible(), 'without scripts there is no text'); check(!await p.locator('[data-search]').isVisible() && !await p.locator('[data-copy] button').first().isVisible().catch(() => false), 'without scripts a dead button shows'); await p.locator('[popovertarget=docs-menu]').click(); check(await p.locator('#docs-menu').isVisible(), 'without scripts the menu does not open')
    await p.setViewportSize({width: 1440, height: 1000}); await p.goto(`${url}/docs/${tried}/`); check(await p.locator('#docs-menu').isVisible(), 'without scripts there is no menu')
  },
  async pictures() {
    if (!shots) return
    fs.mkdirSync(shots, {recursive: true}); const save = (p, name, more) => p.screenshot({path: path.join(shots, name + '.png'), ...more})
    const wide = await open(1440, tried), phone = await open(390, tried)
    await Promise.all([(async () => { await save(wide, 'wide'); await wide.evaluate(() => scrollTo(0, 1500)); await wide.waitForTimeout(100); await save(wide, 'wide-middle'); await wide.evaluate(() => scrollTo(0, 1e7)); await wide.waitForTimeout(100); await save(wide, 'wide-end'); await wide.keyboard.press('/'); await wide.keyboard.type('project'); await wide.waitForTimeout(200); await save(wide, 'wide-search'); await wide.keyboard.press('Escape'); await wide.evaluate(() => { document.documentElement.classList.add('light'); scrollTo(0, 0) }); await wide.waitForTimeout(200); await save(wide, 'wide-light') })(),
      (async () => { await save(phone, 'phone'); await phone.evaluate(() => scrollTo(0, 1500)); await save(phone, 'phone-middle'); await phone.locator('[popovertarget=docs-menu]').click(); await save(phone, 'phone-menu'); await phone.keyboard.press('Escape'); await phone.locator('[data-search]').click(); await phone.keyboard.type('project'); await phone.waitForTimeout(200); await save(phone, 'phone-search') })()])
  },
}
await Promise.all(Object.entries(jobs).map(([name, job]) => job().catch(e => faults.push(`${name}: ${e.message.split('\n')[0]}`))))
await b.close(); server.close()
for (const note of notes) console.log('later', note)
for (const fault of new Set(faults)) console.log('WRONG', fault)
console.log(`${root}: ${order.length} pages, tried on ${tried}: ${faults.length ? faults.length + ' faults' : 'all good'}`)
process.exit(faults.length ? 1 : 0)

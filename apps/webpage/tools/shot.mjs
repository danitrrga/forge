// node tools/shot.mjs 1440 390 ... : the whole page, finished state, at each width, as shots/W.png. node tools/shot.mjs live : the running page: errors, overflow, links, what moves.
import fs from 'fs'; import path from 'path'
import pw from 'playwright-core'

const b = await pw.chromium.launch({channel: 'chrome', args: ['--headless=new', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']})
const url = process.env.URL || 'http://localhost:4321/'; fs.mkdirSync('shots', {recursive: true})
await Promise.all(process.argv.slice(2).map(async a => {
  if (a.startsWith('core:')) { const n = a.slice(5), p = await b.newPage({viewport: {width: 1440, height: 1000}, deviceScaleFactor: 2}); p.on('pageerror', e => console.log(a, 'ERROR', e.message)); await p.goto(url + '?still&core=' + n); await p.waitForTimeout(1200); await p.locator('.core-art').screenshot({path: `shots/core-${n}.png`}); return }
  const live = a === 'live', w = live ? 1440 : +a, p = await b.newPage({viewport: {width: w, height: w < 700 ? 844 : 1000}}); p.on('pageerror', e => console.log(a, 'ERROR', e.message)); p.on('requestfailed', r => console.log(a, 'MISSING', r.url()))
  await p.goto(url + (live ? '' : '?still')); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(live ? 1000 : 1200)
  const over = await p.evaluate(() => { const W = document.documentElement.clientWidth; return {page: document.documentElement.scrollWidth - W, height: document.documentElement.scrollHeight, chat: (e => e.scrollHeight - e.clientHeight)(document.querySelector('.ch')), out: [...document.querySelectorAll('h1,h2,h3,p,a,button,.cap,.me,.blue,.pop,.app')].filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.right > W + 1 || r.left < -1) && !e.closest('.o') }).map(e => e.className || e.tagName).slice(0, 6), deadAnchors: [...document.querySelectorAll('a[href^="#"]')].map(e => e.hash).filter(h => h.length > 1 && !document.querySelector(h))} })
  console.log(a, JSON.stringify(over))
  if (live) { await p.locator('.stage').scrollIntoViewIfNeeded(); await p.waitForFunction(() => document.querySelectorAll('.stage .seen').length > 24, null, {timeout: 45000}).catch(() => console.log('chat DID NOT PLAY')); console.log('chat', await p.evaluate(() => document.querySelectorAll('.stage .seen').length), 'parts seen'); await p.locator('.core-art').scrollIntoViewIfNeeded(); await p.waitForTimeout(1500); console.log('core', await p.evaluate(() => document.querySelectorAll('.core-art .flat .hot').length), 'wires lit'); await p.locator('.os button').nth(0).click(); console.log('linux shown', await p.locator('[data-os=linux]').isVisible(), 'windows shown', await p.locator('[data-os=windows]').isVisible()); await p.locator('.q summary').nth(2).click(); console.log('answer open', await p.locator('.q').nth(2).evaluate(e => e.open)) }
  else await p.screenshot({path: `shots/${a}.png`, fullPage: true})
})); await b.close()

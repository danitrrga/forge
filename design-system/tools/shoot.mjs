// node tools/shoot.mjs [width] : a picture of every part, in shots/<part>.png (shots/<width>/ for another width)
import fs from 'fs'; import path from 'path'; import {pathToFileURL} from 'url'; import {open} from './browser.mjs';
const root = path.join(path.dirname(path.resolve(process.argv[1])), '..'), w = +(process.argv[2] || 1376), out = path.join(root, 'shots', w === 1376 ? '' : String(w));
const url = pathToFileURL(path.join(root, 'index.html')).href, b = await open(); fs.mkdirSync(out, {recursive: true});
const p = await b.newPage({viewport: {width: w, height: 1000}, deviceScaleFactor: 2, reducedMotion: 'reduce'}); await p.goto(url); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(600);
let n = 0; for (const s of await p.$$('[data-part]')) { await s.screenshot({path: path.join(out, await s.getAttribute('data-part') + '.png')}); n++ }
console.log(n, 'pictures in', path.relative(root, out)); await b.close();

// node tools/compare.mjs BEFORE AFTER 1440 820 390 : compares the pictures BEFORE/W.png and AFTER/W.png pixel by pixel and says how many differ, and where.
import fs from 'fs'; import path from 'path'
import pw from 'playwright-core'

const [before, after, ...widths] = process.argv.slice(2), read = (d, w) => 'data:image/png;base64,' + fs.readFileSync(path.join(d, w + '.png')).toString('base64')
const b = await pw.chromium.launch({channel: 'chrome', args: ['--headless=new']}); let bad = 0
await Promise.all(widths.map(async w => {
  const p = await b.newPage(), r = await p.evaluate(async files => {
    const [x, y] = await Promise.all(files.map(async f => { const i = await createImageBitmap(await (await fetch(f)).blob()), c = new OffscreenCanvas(i.width, i.height), g = c.getContext('2d'); g.drawImage(i, 0, 0); return g.getImageData(0, 0, i.width, i.height) }))
    if (x.width !== y.width || x.height !== y.height) return `the sizes differ: ${x.width}x${x.height}, ${y.width}x${y.height}`
    let n = 0, most = 0, box = [1e9, 1e9, 0, 0]
    for (let k = 0; k < x.data.length; k += 4) { const d = Math.max(...[0, 1, 2, 3].map(c => Math.abs(x.data[k + c] - y.data[k + c]))); if (!d) continue; n++; most = Math.max(most, d); const X = k / 4 % x.width, Y = Math.floor(k / 4 / x.width); box = [Math.min(box[0], X), Math.min(box[1], Y), Math.max(box[2], X), Math.max(box[3], Y)] }
    return n ? `${n} of ${x.width * x.height} pixels differ, by ${most} of 255 at most, inside ${box}` : 0
  }, [read(before, w), read(after, w)])
  if (r) bad++; console.log(w, r || '0 pixels differ')
}))
await b.close(); process.exit(bad ? 1 : 0)

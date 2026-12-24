// node tools/serve.mjs [folder] [port] : the built page as the live site gives it: compressed, and only the files in _astro are kept by the browser. dist and 4340 when left out.
import fs from 'fs'; import http from 'http'; import path from 'path'; import zlib from 'zlib'
const root = path.resolve(process.argv[2] ?? 'dist'), port = +(process.argv[3] ?? 4340)
const types = {html: 'text/html; charset=utf-8', css: 'text/css; charset=utf-8', js: 'application/javascript; charset=utf-8', svg: 'image/svg+xml', woff2: 'font/woff2', webp: 'image/webp', png: 'image/png', jpg: 'image/jpeg', avif: 'image/avif'}
const packed = new Map()
http.createServer((ask, answer) => {
  let at = decodeURIComponent(ask.url.split('?')[0]); if (at.endsWith('/')) at += 'index.html'
  const file = path.join(root, at)
  if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) return answer.writeHead(404).end('Not here')
  const kind = path.extname(file).slice(1), etag = `"${fs.statSync(file).mtimeMs}"`
  const head = {'Content-Type': types[kind] ?? 'application/octet-stream', ETag: etag, 'Cache-Control': at.startsWith('/_astro/') ? 'public, max-age=31536000, immutable' : /^\/(agents\/|logo-small)/.test(at) ? 'public, max-age=3600, stale-while-revalidate=604800' : 'public, max-age=0, must-revalidate'}
  if (ask.headers['if-none-match'] === etag) return answer.writeHead(304, head).end()
  let body = fs.readFileSync(file)
  if (/^(html|css|js|svg)$/.test(kind) && /\bbr\b/.test(ask.headers['accept-encoding'] ?? '')) {
    const key = file + etag
    if (!packed.has(key)) packed.set(key, zlib.brotliCompressSync(body))
    body = packed.get(key); head['Content-Encoding'] = 'br'
  }
  answer.writeHead(200, {...head, 'Content-Length': body.length}).end(body)
}).listen(port, () => console.log(`${root} on http://localhost:${port}`))

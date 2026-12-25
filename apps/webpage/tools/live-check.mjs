// node tools/live-check.mjs : asks the live site for what matters, for up to two minutes, because a new domain needs a moment.
import site from '../src/site.ts'
const sites = {[site.url]: ['install', '/']}
const get = (url, more) => fetch(url, {redirect: 'manual', signal: AbortSignal.timeout(10000), ...more})
const wrong = async () => {
  const faults = [], check = (ok, what) => ok || faults.push(what)
  for (const [site, [page, front]] of Object.entries(sites)) try {
    const [own, first, map, lost, md] = await Promise.all([`/docs/${page}/`, '/docs/', '/sitemap.xml', '/docs/no-such-page/', `/docs/${page}.md`].map(x => get(site + x)))
    const text = await own.text(), picture = text.match(/property="og:image" content="([^"]*)"/)?.[1]
    if (front) check(picture && (await get(picture)).headers.get('content-type') === 'image/jpeg', `${site}: the picture for a shared link is missing or does not load`)
    check(own.status === 200 && text.includes(`rel="canonical" href="${site}/docs/${page}/"`), `${site}: /docs/${page}/ does not show its page (${own.status})`)
    check(first.status === 200, `${site}: /docs/ answers ${first.status}`); check(lost.status === 404 && (await lost.text()).includes('No page here'), `${site}: a wrong address does not show the page for it (${lost.status})`)
    check(md.status === 200 && /markdown/.test(md.headers.get('content-type')), `${site}: the Markdown of a page is not served as Markdown`)
    const listed = [...(await map.text()).matchAll(/<loc>([^<]*)</g)].map(m => m[1]); check(listed.length > 10, `${site}: the sitemap is missing`)
    for (const answer of await Promise.all(listed.map(async x => [x, (await get(x)).status]))) check(answer[1] === 200, `${answer[0]} answers ${answer[1]}`)
    const root = await get(site + '/'); if (front) check(root.status === 200 && (await root.text()).includes('href="/docs/">Docs<'), `${site}: the front page does not lead to the docs`); else check(root.status === 307 && root.headers.get('location') === '/docs/', `${site}: the bare address does not lead to /docs/ (${root.status})`)
  } catch (e) { faults.push(`${site}: ${e.cause?.code ?? e.message}`) }
  return faults
}
let faults = await wrong()
for (const end = Date.now() + 120000; faults.length && Date.now() < end; faults = await wrong()) await new Promise(go => setTimeout(go, 5000))
for (const fault of faults) console.log('WRONG', fault)
console.log(faults.length ? `${faults.length} faults on the live site` : 'the site is online and answers as it should')
process.exit(faults.length ? 1 : 0)

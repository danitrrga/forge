// node tools/turns.mjs CASE ROUNDS NAME=URL NAME=URL ... : the films of tools/load.mjs with the builds taking turns, so a busy computer is unfair to none. CASE is for example 1440-slow.
import {spawnSync} from 'child_process'; import fs from 'fs'
const [kase, rounds, ...builds] = process.argv.slice(2), all = {}
for (let r = 1; r <= +rounds; r++) for (const build of r % 2 ? builds : [...builds].reverse()) {
  const [name, url] = build.split(/=(.*)/), id = `${name}-turn${r}`, done = spawnSync('node', ['tools/load.mjs', url, id, '3'], {env: {...process.env, ONLY: kase}, encoding: 'utf8'})
  if (done.status) { console.log('failed', id, done.stderr.slice(-300)); process.exitCode = 1; continue }
  for (const [key, v] of Object.entries(JSON.parse(fs.readFileSync(`shots/load/${id}-${kase}.json`)))) for (const [k, l] of Object.entries(v.ranges)) (((all[key] ??= {})[name] ??= {})[k] ??= []).push(...l)
}
const middle = l => [...l].sort((a, b) => a - b)[l.length >> 1]
for (const [key, names] of Object.entries(all)) for (const [name, v] of Object.entries(names)) console.log(key, name.padEnd(8), Object.entries(v).map(([k, l]) => `${k} ${middle(l)} (${Math.min(...l)}-${Math.max(...l)})`).join('  '), 'loads', v.text.length)

// A headless browser for the tools here. Needs Playwright: from node_modules, or from an earlier `npx playwright`.
import fs from 'fs'; import os from 'os'; import path from 'path'; import {createRequire} from 'module';
const cache = process.platform === 'win32' ? path.join(os.homedir(), 'AppData/Local/npm-cache/_npx') : path.join(os.homedir(), '.npm/_npx');
function find() {
  const from = [import.meta.dirname, ...(fs.existsSync(cache) ? fs.readdirSync(cache).map(d => path.join(cache, d)) : [])];
  for (const d of from) try { return createRequire(path.join(d, 'x.js'))('playwright') } catch {}
  console.log('NOT RUN, NOT ARMED: Playwright is not installed (npx playwright install chromium)'); process.exit(77);
}
export async function open() {
  const {chromium} = find(); try { return await chromium.launch() } catch {}
  const store = path.join(os.homedir(), process.platform === 'win32' ? 'AppData/Local/ms-playwright' : '.cache/ms-playwright');
  for (const d of fs.existsSync(store) ? fs.readdirSync(store).filter(d => /^chromium-/.test(d)) : []) {
    const f = fs.readdirSync(path.join(store, d), {recursive: true}).find(f => /(^|[\\/])chrome(\.exe)?$/.test(f));
    if (f) return chromium.launch({executablePath: path.join(store, d, f), args: ['--headless=new']});
  }
  console.log('NOT RUN, NOT ARMED: no Chromium for Playwright'); process.exit(77);
}

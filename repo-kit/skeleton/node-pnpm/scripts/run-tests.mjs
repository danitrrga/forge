// `pnpm run test`: node --test, failing when it ran no test. node --test exits 0 over an empty or
// missing test/, so a project that deleted its tests would keep a green Tests job; pytest exits 5
// there. A project that moves to another runner replaces this script with that runner's command.
import { spawnSync } from 'node:child_process';

const r = spawnSync(process.execPath, ['--test', '--test-reporter=tap'], {
  encoding: 'utf8',
  stdio: ['inherit', 'pipe', 'inherit'],
});
process.stdout.write(r.stdout);
const ran = Number(/^# tests (\d+)$/m.exec(r.stdout)?.[1] ?? 0);
if (r.status === 0 && ran === 0) {
  console.error('no tests ran: add one under test/ (node --test exits 0 over none)');
  process.exit(1);
}
process.exit(r.status ?? 1);

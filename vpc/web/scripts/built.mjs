// One build with the named areas for look.mjs and fit.mjs, in a folder that goes away with the command.
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { endStages } from './stage.mjs';

export const web = resolve(dirname(fileURLToPath(import.meta.url)), '..');

/** An area whose scenes open pages of other areas: talking has its button on the overview and its choice of devices on the Sound page. */
const BESIDE = { talk: ['overview', 'devices'] };
export const toBuild = (areas) => [...new Set(areas.flatMap((name) => [name, ...(BESIDE[name] ?? [])]))];

/** `areas`: names, 'all' or none. `VPC_DIST` names a folder that is built already. */
export async function withBuild(areas, work) {
  const built = process.env.VPC_DIST;
  const dist = built || mkdtempSync(join(tmpdir(), 'vpc-look-'));
  const clear = () => { if (!built) rmSync(dist, { recursive: true, force: true }); };
  // A run that is ended from outside (a time limit) reaches no `finally`: the folder would stay for ever. And without a word of ours the
  // browser alone would end, because its library listens too, and the run would go on without it.
  for (const signal of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.once(signal, () => { clear(); process.exit(1); });
  try {
    if (!built) {
      const env = { ...process.env, ...(areas.includes('all') ? {} : { VPC_AREAS: toBuild(areas).join(',') }) };
      // Vite refuses a second build of the same project; each of these has an output folder of its own, so several may run at once.
      const options = ['--bypass-lock', '--outDir', dist, '--emptyOutDir', '--logLevel', 'warn'];
      execFileSync(join(web, 'node_modules/.bin/vite'), ['build', ...options], { cwd: web, env, stdio: 'inherit' });
      // The offline page gets its colours, and the manifests of the tests are written, only by this step.
      execFileSync(process.execPath, [join(web, 'scripts/manifests.mjs'), dist, '--manifests'], { cwd: web, stdio: ['ignore', 'ignore', 'inherit'] });
    }
    await work(dist);
  } finally {
    clear();
    await endStages();
  }
}

/** Works through the list, each in a browser window of its own: two at once, or as many as `VPC_AT_ONCE` says (1 where memory is short). */
export const inWindows = (list, work) =>
  Promise.all(Array.from({ length: Math.max(1, Number(process.env.VPC_AT_ONCE) || 2) }, async () => { while (list.length) await work(list.shift()); }));

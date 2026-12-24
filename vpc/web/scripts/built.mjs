// One build with the named areas for look.mjs and fit.mjs, in a folder that goes away with the command.
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { endStages } from './stage.mjs';

export const web = resolve(dirname(fileURLToPath(import.meta.url)), '..');

/** `areas`: names, 'all' or none. `VPC_DIST` names a folder that is built already. */
export async function withBuild(areas, work) {
  const built = process.env.VPC_DIST;
  const dist = built ?? mkdtempSync(join(tmpdir(), 'vpc-look-'));
  try {
    if (!built) {
      const env = { ...process.env, ...(areas.includes('all') ? {} : { VPC_AREAS: areas.join(',') }) };
      execFileSync(join(web, 'node_modules/.bin/vite'), ['build', '--outDir', dist, '--emptyOutDir', '--logLevel', 'warn'], { cwd: web, env, stdio: 'inherit' });
    }
    await work(dist);
  } finally {
    await endStages();
    if (!built) rmSync(dist, { recursive: true, force: true });
  }
}

/** Works through the list, each in a browser window of its own: two at once, or as many as `VPC_AT_ONCE` says (1 where memory is short). */
export const inWindows = (list, work) =>
  Promise.all(Array.from({ length: Number(process.env.VPC_AT_ONCE ?? 2) }, async () => { while (list.length) await work(list.shift()); }));

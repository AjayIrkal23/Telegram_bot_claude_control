// Before all scenarios: the page, built once into a folder of this run, and the fixtures of its PCs. What it returns
// takes both away again.
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { writeFixtures } from './fixtures.ts';

const web = join(import.meta.dirname, '..');

export default function setup() {
  const folder = mkdtempSync(join(tmpdir(), 'vpc-e2e-'));
  const dist = join(folder, 'dist');
  const clear = () => rmSync(folder, { recursive: true, force: true });
  try {
    execFileSync(join(web, 'node_modules/.bin/vite'), ['build', '--bypass-lock', '--outDir', dist, '--emptyOutDir', '--logLevel', 'warn'], { cwd: web, stdio: 'inherit' });
    // The offline page gets its colours, and the manifests of the tests are written, only by this step.
    execFileSync(process.execPath, [join(web, 'scripts/manifests.mjs'), dist, '--manifests'], { cwd: web, stdio: ['ignore', 'ignore', 'inherit'] });
    writeFixtures(join(folder, 'fixtures'));
  } catch (error) {
    clear();
    throw error;
  }
  process.env.VPC_E2E = folder;                 // the workers read it
  return clear;
}

// What only a real browser can say about the installed app (tests.md 1): the service worker in both registrations, a message for each, the
// tap, what another app shares, the offline page, and whether Chrome would install it.   node scripts/pwa-check.mjs
// It serves `public/`, the made manifests and a small page from inside this process, on 127.0.0.1 with a random port, and ends with it. No
// push service is called: the messages come through Chrome's own tools. The profile is a new folder that goes away.
//   VPC_SHOTS=<folder>   pictures of the offline page at 390 x 844 and 1440 x 900, light and dark
//   VPC_ONLY=<part of a name>   only these checks
import { chromium } from '@playwright/test';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { extname, join } from 'node:path';
import { web } from './built.mjs';
import { pcs, run as make } from './manifests.mjs';
import { checks } from './pwa-checks.mjs';
import { deafChecks } from './pwa-deaf.mjs';
import { launchCheck } from './pwa-launch.mjs';
import { chrome } from './chrome.mjs';

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.png': 'image/png', '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json' };
const PAGE = '<!doctype html><head><title>page</title><link rel="manifest" href="/manifest.webmanifest"></head><p>page</p><script src="/page.js"></script>';
const SCRIPT = `
window.heard = [];
navigator.serviceWorker.addEventListener('message', ({ data, ports }) => { ports[0]?.postMessage(true); window.heard.push(data); });
const settled = async (one) => {
  while (one.installing || one.waiting || one.active?.state !== 'activated') await new Promise((later) => setTimeout(later, 20));
};
window.registered = Promise.all(['/', '/push/girni/'].map((scope) => navigator.serviceWorker.register('/sw.js', { scope, updateViaCache: 'none' }).then(settled)));`;

const folder = mkdtempSync(join(tmpdir(), 'vpc-pwa-'));
const site = join(folder, 'site');
cpSync(join(web, 'public'), site, { recursive: true });
mkdirSync(join(site, 'tg'));
writeFileSync(join(site, 'index.html'), PAGE);
writeFileSync(join(site, 'tg/index.html'), PAGE);
writeFileSync(join(site, 'page.js'), SCRIPT);
make(site, { manifests: true });

/** `silent`: it takes a request and hangs up after 10 s, as the server does when a PC is off (contracts 3). `worker` stands behind sw.js,
 *  for a new version of it; `pcs` is another list of PCs. */
const door = { silent: false, worker: '', pc: pcs[0].name, pcs, asked: [] };
const server = createServer((request, answer) => {
  const { pathname } = new URL(request.url, 'http://x');
  door.asked.push(pathname);
  if (door.silent) { setTimeout(() => request.socket.destroy(), 10_000).unref(); return; }
  const path = join(site, pathname.endsWith('/') ? `${pathname}index.html` : pathname === '/manifest.webmanifest' ? `manifests/${door.pc}.webmanifest` : pathname);
  const headers = { 'Content-Type': TYPES[extname(path)] ?? 'text/plain', 'Cache-Control': 'no-cache' };
  if (pathname === '/config.json') answer.writeHead(200, headers).end(JSON.stringify({ pc: door.pc, build: '1', pcs: door.pcs }));
  else if (request.method !== 'GET' || !existsSync(path)) answer.writeHead(404).end('not found');
  else answer.writeHead(200, headers).end(pathname === '/sw.js' ? readFileSync(path, 'utf8') + door.worker : readFileSync(path));
});
await new Promise((up) => { server.listen(0, '127.0.0.1', up); });
const origin = `http://127.0.0.1:${server.address().port}`;

const context = await chromium.launchPersistentContext(join(folder, 'profile'), { ...chrome, viewport: { width: 390, height: 844 } });
const wanted = Object.entries({ ...checks, ...deafChecks, ...launchCheck }).filter(([name]) => name.includes(process.env.VPC_ONLY ?? ''));
let failed = 0;
try {
  await context.grantPermissions(['notifications'], { origin });
  for (const [name, check] of wanted) {
    const page = await context.newPage();
    page.setDefaultTimeout(25_000);
    try {
      await page.goto(`${origin}/`);
      await page.evaluate(() => window.registered);
      await check({ page, context, door, origin, shots: process.env.VPC_SHOTS });
      console.log(`ok ${name}`);
    } catch (error) {
      failed += 1;
      console.log(`FAILED ${name}\n   ${String(error.stack ?? error).split('\n').slice(0, 6).join('\n   ')}`);
    }
    Object.assign(door, { silent: false, pc: pcs[0].name, pcs });      // not the worker: another file would be another update in the next check
    await context.setOffline(false);
    await page.close();
  }
} finally {
  await context.close();
  server.closeAllConnections();
  await new Promise((down) => { server.close(down); });
  rmSync(folder, { recursive: true, force: true });
}
console.log(failed ? `${failed} of ${wanted.length} failed` : `all ${wanted.length} passed`);
process.exitCode = failed ? 1 : 0;

import { createRequire } from 'node:module';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { connect } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import assert from 'node:assert/strict';
const { chromium } = createRequire('/home/mercy/.cache/bot-next/vpc/web/package.json')('@playwright/test');
const about = JSON.parse(process.argv[2]);
const admin = (pc, cmd, more = {}) => new Promise((done, fail) => {
  const socket = connect(about.pcs[pc].root_socket, () => socket.write(`${JSON.stringify({ id: 1, op: 'admin', cmd, ...more })}\n`));
  let text = '';
  socket.on('data', (data) => { text += data; if (text.includes('\n')) { socket.end(); const answer = JSON.parse(text); answer.ok ? done(answer.data) : fail(new Error(text)); } });
  socket.on('error', fail);
});
const kept = async () => (await fetch(`${about.push}/kept`)).json();
const later = (seconds) => writeFileSync(about.clock, String(Number(readFileSync(about.clock, 'utf8')) + seconds));
const until = async (look, what, ms = 10_000) => { const end = Date.now() + ms; for (;;) { const found = await look(); if (found) return found; if (Date.now() > end) throw new Error(`${what} did not come`); await new Promise((r) => setTimeout(r, 100)); } };
const profile = mkdtempSync(join(tmpdir(), 'vpc-whole-'));
const context = await chromium.launchPersistentContext(profile, {
  channel: 'chrome', viewport: { width: 390, height: 844 }, ignoreHTTPSErrors: true, isMobile: true, hasTouch: true,
  userAgent: 'Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36',
  args: [`--host-resolver-rules=MAP pc.docketrun.in:443 127.0.0.1:${about.port}, MAP pc-girni.docketrun.in:443 127.0.0.1:${about.port}`, `--ignore-certificate-errors-spki-list=${about.spki}`],
});
const say = (...words) => console.log('  ', ...words);
try {
  await context.grantPermissions(['notifications'], { origin: 'https://pc.docketrun.in' });
  await context.exposeFunction('newSub', async (key) => (await fetch(`${about.push}/new`, { method: 'POST', body: JSON.stringify({ key }) })).json());
  await context.addInitScript(() => {
    const at = (scope) => `sub ${scope}`;
    const bytes = (text) => Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0)).buffer;
    Object.defineProperty(ServiceWorkerRegistration.prototype, 'pushManager', { get() {
      const { scope } = this;
      const view = (kept) => ({ endpoint: kept.endpoint, options: { applicationServerKey: bytes(kept.key) }, getKey: (name) => bytes(kept.keys[name]), unsubscribe: async () => { localStorage.removeItem(at(scope)); return true; } });
      return {
        getSubscription: async () => { const kept = localStorage.getItem(at(scope)); return kept ? view(JSON.parse(kept)) : null; },
        subscribe: async ({ applicationServerKey }) => {
          const key = btoa(String.fromCharCode(...applicationServerKey)).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');
          const made = { ...await window.newSub(key), key };
          localStorage.setItem(at(scope), JSON.stringify(made));
          return view(made);
        },
      };
    } });
  });
  const page = context.pages()[0] ?? await context.newPage();
  page.setDefaultTimeout(8000);
  const problems = [];
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) problems.push(m.text().slice(0, 200)); });
  page.on('pageerror', (e) => problems.push(String(e)));
  const pin = async () => { for (const digit of about.pin) await page.getByRole('button', { name: digit, exact: true }).click(); await page.getByRole('button', { name: 'Unlock', exact: true }).click(); };
  const connectPc = async (name) => {
    const { code } = await admin(name, 'pair');
    await page.getByLabel('Pairing code').fill(code);
    await page.getByRole('button', { name: 'Connect', exact: true }).click();
  };
  await page.goto('https://pc.docketrun.in/');
  assert.equal(await page.evaluate(() => 'started' in document.documentElement.dataset || new Promise((r) => setTimeout(() => r('started' in document.documentElement.dataset), 1500))), true);
  await connectPc('mercy');
  await page.getByRole('button', { name: 'Unlock mercy' }).waitFor().catch(() => {});
  await page.goto('https://pc.docketrun.in/?pc=mercy&view=app');
  say('address', await page.evaluate(() => JSON.stringify(history.state)));
  await page.getByText('Unlock mercy to see and change it').click();
  await pin();
  await page.getByRole('button', { name: 'Not now' }).click();
  await page.waitForTimeout(400);
  await page.getByRole('switch', { name: 'Notifications of mercy' }).click();
  await page.getByText('What mercy tells you here').waitFor();
  const devices = () => JSON.parse(readFileSync(join(about.dirs.mercy, 'root/devices.json'), 'utf8')).devices;
  say('in devices.json:', Object.values(devices()).map(({ push }) => [push.kinds.join(), push.sub.endpoint.slice(0, 30)]));
  await page.getByRole('button', { name: 'Send a test' }).click();
  await page.getByText('Sent. Did it arrive?').waitFor();
  const [test] = await kept();
  say('the test:', test.text);
  // into the worker of the page, as the browser would
  const cdp = await context.newCDPSession(page);
  const scopes = {};
  cdp.on('ServiceWorker.workerRegistrationUpdated', ({ registrations }) => registrations.forEach(({ scopeURL, registrationId }) => { scopes[new URL(scopeURL).pathname] = registrationId; }));
  await cdp.send('ServiceWorker.enable');
  await until(() => scopes['/'], 'the registration');
  await cdp.send('ServiceWorker.deliverPushMessage', { origin: 'https://pc.docketrun.in', registrationId: scopes['/'], data: test.text });
  const worker = context.serviceWorkers()[0];
  const shown = await until(() => worker.evaluate(async () => (await self.registration.getNotifications()).map(({ title, body, tag, data }) => ({ title, body, tag, data }))[0]), 'the notification');
  say('shown:', JSON.stringify(shown));
await worker.evaluate(async () => { (await self.registration.getNotifications()).forEach((one) => one.close()); });
  // a stranger asks: five wrong PINs lock out, one push and a silent message in the chat
  await admin('mercy', 'lock_all');
  await until(() => Object.values(devices()).every(({ push }) => push.sub === null), 'the end of the subscription');
  say('after Lock everything:', Object.values(devices()).map(({ push }) => [push.sub, push.kinds.length]));
  await page.goto('https://pc.docketrun.in/?pc=mercy&view=app');
  await page.getByText('Unlock mercy to see and change it').click();
  await pin();
  await until(() => Object.values(devices()).every(({ push }) => push.sub), 'the subscription again, without a tap');
  say('after the next unlock it is there again');
  // another PC, other registration, other key
  if (await page.getByRole('dialog').isVisible()) { say('dialog:', (await page.getByRole('dialog').innerText()).slice(0, 80)); await page.keyboard.press('Escape'); }
  await page.goto('https://pc.docketrun.in/');
  await page.getByRole('button', { name: 'Connect girni' }).click();
  await connectPc('girni');
  await page.waitForTimeout(800);
  await page.goto('https://pc.docketrun.in/?pc=girni&view=app');
  await page.getByText('Unlock girni to see and change it').click();
  await pin();
  await page.waitForTimeout(1500);
  say('a dialog after the unlock of girni:', await page.getByRole('dialog').isVisible() && (await page.getByRole('dialog').innerText()).slice(0, 60));
  if (await page.getByRole('button', { name: 'Not now' }).isVisible()) await page.getByRole('button', { name: 'Not now' }).click();
  await page.waitForTimeout(400);
  await page.getByRole('switch', { name: 'Notifications of girni' }).click();
  await page.getByText('What girni tells you here').waitFor();
  say('registrations:', await page.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).map(({ scope }) => scope)));
  say('girni has no own notifications to offer:', !await page.getByText('girni\'s own notifications').isVisible());
  await page.getByRole('button', { name: 'Remove' }).isVisible();
  const before = (await kept()).length;
  // a second device is connected at the PC girni: the phone hears of it
  const id = Object.keys(JSON.parse(readFileSync(join(about.dirs.girni, 'root/devices.json'), 'utf8')).devices)[0];
  say('girni knows', id.length);
  await admin('girni', 'remove', { device: id });
  await page.waitForTimeout(300);
  say('kept by the service:', (await kept()).map(({ text }) => JSON.parse(text).notification).map(({ title, body, navigate }) => `${title}: ${body} -> ${navigate}`), before);
  say('console:', problems);
} catch (error) {
  await context.pages()[0].screenshot({ path: join(tmpdir(), 'whole.png') });
  throw error;
} finally {
  await context.close();
  rmSync(profile, { recursive: true, force: true });
}

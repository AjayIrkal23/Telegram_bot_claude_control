// The checks of pwa-check.mjs, one after the other in one browser. Each gets a new page on which both registrations stand.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { web } from './built.mjs';

/** The worker of this scope. Chrome stops an idle one; evaluate() starts it again. */
export async function worker(context, scope) {
  for (const one of context.serviceWorkers()) {
    if (await one.evaluate(() => new URL(self.registration.scope).pathname).catch(() => '') === scope) return one;
  }
  throw new Error(`no worker for ${scope}`);
}

const shown = async (context, scope) => (await worker(context, scope)).evaluate(async () => (await self.registration.getNotifications())
  .map(({ title, body, tag, silent, icon, badge, data, actions }) => ({ title, body, tag, silent, icon, badge, data, actions })));
/** Closing takes a moment, and one with the same tag that came meanwhile would go too. */
const clear = async (context, scope) => (await worker(context, scope)).evaluate(async () => {
  for (const one of await self.registration.getNotifications()) one.close();
  while ((await self.registration.getNotifications()).length) await new Promise((later) => { setTimeout(later, 20); });
  await new Promise((later) => { setTimeout(later, 100); });
});

/**
 * Hands a message to a registration as the browser would after decrypting it, and gives back the notification. Chrome's own tool loses one
 * now and then (once in about eighty), so it is handed over again when nothing came of it.
 */
export async function deliver({ page, context, origin }, scope, text) {
  const cdp = await context.newCDPSession(page);          // stays open until the page goes: closed at once, the message is lost
  const found = {};
  cdp.on('ServiceWorker.workerRegistrationUpdated', ({ registrations }) => registrations.forEach(({ scopeURL, registrationId }) => { found[new URL(scopeURL).pathname] = registrationId; }));
  await cdp.send('ServiceWorker.enable');
  for (let i = 0; !found[scope] && i < 50; i += 1) await page.waitForTimeout(50);
  const data = typeof text === 'string' ? text : JSON.stringify(text);
  for (let i = 0; i < 90; i += 1) {
    if (i % 30 === 0) await cdp.send('ServiceWorker.deliverPushMessage', { origin, registrationId: found[scope], data });
    const all = await shown(context, scope);
    if (all.length) return all[0];
    await page.waitForTimeout(50);
  }
  throw new Error(`no notification for ${data.slice(0, 200)}`);
}

async function until(look, what) {
  for (let i = 0; i < 100; i += 1) {
    const found = await look();
    if (found && (!Array.isArray(found) || found.length)) return found;
    await new Promise((later) => { setTimeout(later, 50); });
  }
  throw new Error(`${what} did not come`);
}

const message = (over = {}) => ({ web_push: 8030, notification: {
  title: 'mercy', body: 'Upgrade 12 packages has ended.', lang: 'en', navigate: '/?pc=mercy&view=activity', tag: 'mercy:job:1', silent: false, ...over } });
export const tap = async (context, scope, action = '') => (await worker(context, scope)).evaluate(async (chosen) => {
  const [notification] = await self.registration.getNotifications();
  self.dispatchEvent(new NotificationEvent('notificationclick', { notification, action: chosen }));
}, action);

export const checks = {
  async 'Chrome would install every PC\'s page, each under its own name'({ page, context, door, origin }) {
    const cdp = await context.newCDPSession(page);
    for (const [pc, name] of [['girni', 'Docketrun Assist girni'], ['mercy', 'Docketrun Assist']]) {
      door.pc = pc;
      await page.goto(`${origin}/`);
      await page.waitForFunction(() => navigator.serviceWorker.controller);
      const { installabilityErrors } = await cdp.send('Page.getInstallabilityErrors');
      assert.deepEqual(installabilityErrors, []);
      const { data, errors } = await cdp.send('Page.getAppManifest');
      assert.deepEqual([JSON.parse(data).name, errors], [name, []]);
    }
  },

  async 'a new worker takes over at once, and the page stays as it is'({ page, context, door }) {
    await page.evaluate(() => { window.mark = 'still here'; });
    door.worker = '\nself.version = "second";';
    await page.evaluate(async () => { for (const one of await navigator.serviceWorker.getRegistrations()) await one.update(); });
    for (const scope of ['/', '/push/girni/']) {
      await until(async () => (await worker(context, scope)).evaluate(() => self.version).catch(() => ''), `the new worker of ${scope}`);
    }
    assert.equal(await page.evaluate(() => window.mark), 'still here');
    assert.equal(await page.evaluate(async () => (await navigator.serviceWorker.getRegistration('/')).waiting), null);
  },

  async 'it keeps the offline page and nothing else'({ page, door }) {
    await page.reload();
    const kept = await page.evaluate(async () => (await Promise.all((await caches.keys()).map(async (name) => (await (await caches.open(name)).keys()).map(({ url }) => `${name} ${new URL(url).pathname}`)))).flat().sort());
    assert.deepEqual(kept, ['app-1 /offline/no-network', 'app-1 /offline/pc', 'app-1 /offline/silent']);
    door.asked.length = 0;
    await page.reload();
    assert.ok(door.asked.includes('/') && door.asked.includes('/page.js'), 'page and script come from the PC');
  },

  async 'a message for each registration speaks in the name of its own PC'(given) {
    const { context, page } = given;
    const mercy = await deliver(given, '/', message({ actions: [{ action: 'lock', title: 'Lock everything', navigate: '/?view=lock' }, { action: 'x', title: 'x', navigate: '/' }] }));
    assert.deepEqual([mercy.title, mercy.body, mercy.tag], ['mercy', 'Upgrade 12 packages has ended.', 'mercy:job:1']);
    assert.deepEqual([new URL(mercy.icon).pathname, new URL(mercy.badge).pathname], ['/icons/mercy-192.png', '/icons/badge-96.png']);
    assert.deepEqual(mercy.actions.map(({ action }) => action), ['lock'], 'one button at most');
    assert.equal(mercy.silent, true, 'a window of the app is on view');
    const girni = await deliver(given, '/push/girni/', message({ title: 'mercy', tag: 'mercy:access' }));
    assert.deepEqual([girni.title, girni.tag, new URL(girni.icon).pathname], ['girni', 'girni:access', '/icons/girni-192.png']);
    await page.goto('about:blank');
    await clear(context, '/');
    assert.equal((await deliver(given, '/', message())).silent, false, 'nobody looks: it may ring');
    await clear(context, '/');
    assert.equal((await deliver(given, '/', message({ silent: true }))).silent, true);
    for (const broken of ['not JSON', '{}', '{"notification": null}', '{"notification": {"actions": 7}}']) {
      await clear(context, '/');
      assert.equal((await deliver(given, '/', broken)).title, 'mercy');
    }
    await clear(context, '/');
    await clear(context, '/push/girni/');
  },

  async 'the words that vpc-root writes arrive as they are'(given) {
    const { context, origin } = given;
    const vpc = join(web, '..');
    const written = execFileSync(join(vpc, '.venv/bin/python'), ['-B', '-c', `
import sys
sys.path.insert(0, ${JSON.stringify(join(vpc, '..'))})
from vpc.root.push.message import Note, build
note = Note("access", "A browser wants to control mercy: <b>Chrome</b> on Windows \\u00e4\\u20ac\\U0001f600", "approve", "ask", False, 1766500000)
sys.stdout.buffer.write(build("mercy", ${JSON.stringify(origin)}, note, False))`], { encoding: 'utf8' });
    await given.page.goto('about:blank');
    const { title, body, tag, silent, data, actions } = await deliver(given, '/', written);
    assert.deepEqual([title, body, tag, silent], ['mercy', 'A browser wants to control mercy: <b>Chrome</b> on Windows ä€😀', 'mercy:ask', false]);
    assert.deepEqual(data, { '': `${origin}/?pc=mercy&view=approve`, lock: `${origin}/?view=lock` });
    assert.deepEqual(actions.map(({ title: name }) => name), ['Lock everything']);
    await clear(context, '/');
  },

  async 'a tap reaches the open page without loading it, and opens a window when there is none'(given) {
    const { page, context, origin } = given;
    await page.evaluate(() => { window.mark = 'still here'; });
    for (const [scope, navigate, action, to] of [
      ['/', '/?pc=mercy&view=activity', '', '/?pc=mercy&view=activity'], ['/push/girni/', '/?pc=girni&view=terminal', '', '/?pc=girni&view=terminal'],
      ['/', '/?pc=mercy&view=paired', 'lock', '/?view=lock'], ['/', 'https://evil.example/?view=lock', '', '/'], ['/', '/tg/?x', '', '/'], ['/', 'javascript:alert(1)', '', '/'],
    ]) {
      await deliver(given, scope, message({ navigate, actions: [{ action: 'lock', title: 'Lock everything', navigate: '/?view=lock' }] }));
      await tap(context, scope, action);
      const heard = await until(() => page.evaluate(() => window.heard.splice(0)), `the tap for ${navigate}`);
      assert.deepEqual(heard, [{ t: 'open', to: origin + to }], navigate);
      assert.deepEqual(await shown(context, scope), [], 'the notification has gone');
      await clear(context, scope);
    }
    assert.equal(await page.evaluate(() => window.mark), 'still here');
    await page.goto(`${origin}/tg/`);                      // Telegram's page in a browser is no window of the installed app
    await deliver(given, '/', message());
    await (await worker(context, '/')).evaluate(() => { self.clients.openWindow = async (to) => { self.opened = to; }; });
    await tap(context, '/');
    assert.equal(await until(async () => (await worker(context, '/')).evaluate(() => self.opened), 'the new window'), `${origin}/?pc=mercy&view=activity`);
  },

  async 'what another app shares is kept until the page has asked'({ page, origin }) {
    const kept = () => page.evaluate(() => new Promise((done) => {
      const open = indexedDB.open('vpc-share', 1);
      open.onsuccess = () => { open.result.transaction('files').objectStore('files').getAll().onsuccess = async ({ target }) => {
        const all = await Promise.all(target.result.map(async ({ id, at, name, type, file }) => [name, type, await file.text(), typeof id, Date.now() - at < 60_000]));
        open.result.close();
        done(all.sort());
      }; };
    }));
    const share = async (fields) => {
      await page.evaluate((given) => {
        const form = Object.assign(document.createElement('form'), { method: 'POST', action: '/share', enctype: 'multipart/form-data' });
        for (const [name, value] of given) {
          const input = Object.assign(document.createElement('input'), { type: name === 'files' ? 'file' : 'text', name, multiple: true });
          if (name === 'files') {
            const list = new DataTransfer();
            value.forEach(([file, text]) => list.items.add(new File([text], file, { type: 'text/csv' })));
            input.files = list.files;
          } else input.value = value;
          form.append(input);
        }
        document.body.append(form);
        form.submit();
      }, fields);
      await page.waitForURL(`${origin}/?view=share`);
      await page.waitForFunction(() => window.registered);
    };
    await share([['title', 'x'], ['files', [['a.csv', '1'], ['b.csv', '2']]]]);
    assert.deepEqual(await kept(), [['a.csv', 'text/csv', '1', 'string', true], ['b.csv', 'text/csv', '2', 'string', true]]);
    const lay = (count, age) => page.evaluate(([n, ms]) => new Promise((done) => {
      const open = indexedDB.open('vpc-share', 1);
      open.onsuccess = () => {
        const change = open.result.transaction('files', 'readwrite');
        for (let i = 0; i < n; i += 1) change.objectStore('files').put({ id: `old${i}`, at: Date.now() - ms, name: `old${i}`, type: '', file: new File([], 'x') });
        change.oncomplete = () => { open.result.close(); done(); };
      };
    }), [count, age]);
    await lay(3, 86_500_000);
    await share([['title', 'A page'], ['text', ''], ['url', 'https://x.example/']]);
    assert.deepEqual((await kept())[0].slice(0, 3), ['Shared text.txt', 'text/plain', 'A page\nhttps://x.example/']);
    assert.deepEqual((await kept()).map(([name]) => name), ['Shared text.txt', 'a.csv', 'b.csv'], 'what is older than a day has gone');
    await lay(230, 5000);
    await share([['files', Array.from({ length: 150 }, (_, i) => [`new${i}`, ''])]]);
    const names = (await kept()).map(([name]) => name);
    assert.equal(names.length, 200);
    assert.equal(names.filter((name) => name.startsWith('new')).length, 150, 'the newest stay');
    await share([]);
    assert.equal((await kept()).length, 200);
  },

  async 'a PC that is silent gets its page, and the wanted one comes back by itself'({ page, door, origin, shots }) {
    await page.waitForFunction(() => navigator.serviceWorker.controller);
    door.silent = true;
    const began = Date.now();
    await page.goto(`${origin}/?pc=girni&view=screen`);
    assert.ok(Date.now() - began < 10_000, 'within 10 s');
    assert.equal(await page.locator('h1:visible').innerText(), 'mercy does not answer');
    assert.equal(await page.getByRole('link', { name: 'Open girni\'s page' }).getAttribute('href'), 'https://pc-girni.docketrun.in/');
    assert.ok(await page.getByRole('link', { name: 'Try again' }).isVisible());
    if (shots) {
      mkdirSync(shots, { recursive: true });
      for (const colorScheme of ['light', 'dark']) {
        for (const [width, height] of [[390, 844], [1440, 900], [640, 360]]) {
          await page.emulateMedia({ colorScheme });
          await page.setViewportSize({ width, height });
          await page.screenshot({ path: join(shots, `offline-${width}-${colorScheme}.png`) });
        }
      }
    }
    door.silent = false;
    await page.waitForFunction(() => window.registered);
    assert.equal(page.url(), `${origin}/?pc=girni&view=screen`);
  },

  async 'without a network it says so'({ page, context, origin }) {
    await page.waitForFunction(() => navigator.serviceWorker.controller);
    await context.setOffline(true);
    await page.goto(`${origin}/`);
    assert.equal(await page.locator('h1:visible').innerText(), 'This device has no network');
    assert.equal(await page.getByRole('link', { name: 'Open girni\'s page' }).isVisible(), false);
    await context.setOffline(false);
    await page.getByRole('link', { name: 'Try again' }).click();
    await page.waitForFunction(() => window.registered);
  },

  async 'after an update the offline page names what is new'({ page, door, origin }) {
    door.pc = 'girni';
    await page.evaluate(() => navigator.serviceWorker.controller.postMessage({ t: 'renew' }));
    await until(() => page.evaluate(async () => (await (await caches.match('/offline/silent')).text()).includes('girni does not answer')), 'the new names');
    await page.goto(`${origin}/`);
  },
};

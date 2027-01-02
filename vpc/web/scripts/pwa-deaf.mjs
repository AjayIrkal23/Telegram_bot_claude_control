// Checks of pwa-check.mjs: the offline page and notifications together. That page has no script, so it hears nothing of a tap, and a
// tap must not be lost there.
import assert from 'node:assert/strict';
import { deliver, tap, worker } from './pwa-checks.mjs';

/** `named`: what the offline page has to hold first, because an earlier check may have left the names of another PC there. */
const offline = async ({ page, door, origin }, named = 'mercy does not answer') => {
  await page.waitForFunction(() => navigator.serviceWorker.controller);
  await page.evaluate(() => navigator.serviceWorker.controller.postMessage({ t: 'renew' }));
  await page.waitForFunction(async (text) => (await (await caches.match('/offline/silent')).text()).includes(text), named);
  door.silent = true;
  await page.goto(`${origin}/`);
  assert.equal(await page.locator('h1:visible').innerText(), 'mercy does not answer');
  door.silent = false;
};

export const deafChecks = {
  async 'a tap while the offline page is open leads to the page of the notification, not to Home'(given) {
    const { page, context, origin } = given;
    await offline(given);
    await deliver(given, '/', { web_push: 8030, notification: { title: 'mercy', body: 'x', navigate: '/?pc=mercy&view=activity', tag: 'mercy:job:9' } });
    await tap(context, '/');
    await page.waitForFunction(() => window.registered, null, { timeout: 8000 });
    assert.equal(page.url(), `${origin}/?pc=mercy&view=activity`);
  },

  async 'the worker of another PC may not move that window, so it opens one'(given) {
    const { context, origin } = given;
    await offline(given);
    await deliver(given, '/push/girni/', { web_push: 8030, notification: { title: 'girni', body: 'x', navigate: '/?pc=girni&view=terminal', tag: 'girni:term:1' } });
    const girni = await worker(context, '/push/girni/');
    // A real tap permits one step, to the front or a new window, and only for about a second. A made one permits none, so this gives it one.
    await girni.evaluate(() => {
      const from = Date.now();
      let left = 1;
      const step = () => { if (left-- < 1 || Date.now() - from > 1500) throw new DOMException('Not allowed', 'InvalidAccessError'); };
      self.opened = '';
      WindowClient.prototype.focus = async () => step();
      self.clients.openWindow = async (to) => { step(); self.opened = to; };
    });
    await tap(context, '/push/girni/');
    await new Promise((later) => { setTimeout(later, 3500); });
    assert.equal(await girni.evaluate(() => self.opened), `${origin}/?pc=girni&view=terminal`);
  },

  async 'with three PCs the ways to the other pages stand apart'(given) {
    const { page, door } = given;
    door.pcs = ['mercy', 'girni', 'a-third-pc-with-a-long-name'].map((name) => ({ name, host: `pc-${name}.docketrun.in` }));
    await offline(given, 'a-third-pc');
    for (const [width, height] of [[360, 640], [390, 844], [640, 360], [1440, 900]]) {
      await page.setViewportSize({ width, height });
      const boxes = await page.locator('nav a').evaluateAll((all) => all.map((one) => { const { left, top, right, bottom } = one.getBoundingClientRect(); return { left, top, right, bottom }; }));
      assert.equal(boxes.length, 3);
      for (const [i, one] of boxes.entries()) {
        assert.ok(one.left >= 0 && one.right <= width, `inside ${width} px`);
        for (const other of boxes.slice(i + 1)) {
          const apart = Math.max(other.left - one.right, one.left - other.right, other.top - one.bottom, one.top - other.bottom);
          assert.ok(apart >= 7, `${width}x${height}: ${apart} px between two buttons`);
        }
      }
    }
  },
};

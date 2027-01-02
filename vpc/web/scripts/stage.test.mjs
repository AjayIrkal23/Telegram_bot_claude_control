// The stage of the pictures, against a page of a few lines in a real browser.   node --test scripts/*.test.mjs
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { endStages, stage } from './stage.mjs';
import { FIVE, madeUp } from './stagePcs.mjs';

let dist;

before(() => {
  dist = mkdtempSync(join(tmpdir(), 'vpc-stage-'));
  mkdirSync(join(dist, 'tg'));
  const page = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><div id="root"><button>Open</button></div>';
  for (const file of ['index.html', 'tg/index.html']) writeFileSync(join(dist, file), page);
});

after(async () => {
  await endStages();
  rmSync(dist, { recursive: true, force: true });
});

/** A stage that the test closes by itself, also when it fails. */
async function on(t, set) {
  const now = await stage({ dist, ...set });
  t.after(() => now.close());
  return now;
}

test('any number of made-up PCs stand in config.json and answer at their own addresses', async (t) => {
  const now = await on(t, { list: FIVE, page: 'attic', path: ['shed', 'files'], pcs: { cellar: { looks: true } } });
  const config = await now.page.evaluate(() => fetch('/config.json').then((answer) => answer.json()));
  assert.equal(config.pc, 'attic');
  assert.deepEqual(config.pcs.map(({ name }) => name), ['attic', 'shed', 'studio', 'garage', 'cellar']);
  assert.deepEqual(Object.keys(now.pcs), ['attic', 'shed', 'studio', 'garage', 'cellar']);
  assert.equal(now.pcs.studio.options.topics.pcs.peers.length, 4);
  assert.equal(now.pcs.studio.options.topics.pcs.listing, 'attic.example.in');
  // The browser that only looks may not change anything, the others are unlocked.
  const [device] = now.pcs.cellar.devices.values();
  assert.deepEqual([device.control, device.until, device.look > Date.now() / 1000], [false, null, true]);
  await assert.rejects(stage({ dist, list: FIVE, path: ['mercy', 'files'] }), /there is no PC "mercy"/);
});

test('a PC without a desktop reports none of its pages, as its agent does', async (t) => {
  const now = await on(t, { pcs: { mercy: { caps: { gnome: false } } } });
  const { pages } = now.pcs.mercy.options;
  assert.deepEqual([pages.includes('screen'), pages.includes('files'), now.pcs.girni.options.pages], [false, true, undefined]);
});

test('a name of pcs.json beside a made-up one is that PC', async (t) => {
  const now = await on(t, { list: ['girni', madeUp('attic')], page: 'girni' });
  assert.equal(now.pcs.girni.pc.host, 'pc-girni.docketrun.in');
  assert.equal(now.pcs.attic.options.caps.wake, false);
});

/** What the page hears from the client after `post`. */
const heard = (now, type, data) => now.page.evaluate(([name, args]) => new Promise((done) => {
  window.Telegram = { WebView: { receiveEvent: (event, value) => done([event, value]) } };
  window.TelegramWebviewProxy.postEvent(name, args);
}), [type, data ? JSON.stringify(data) : '']);

test('the popup of Telegram is drawn and answers with the button that was tapped', async (t) => {
  const now = await on(t, { door: 'tg' });
  await now.page.evaluate(() => {
    window.got = [];
    window.Telegram = { WebView: { receiveEvent: (event, value) => window.got.push([event, value]) } };
    window.TelegramWebviewProxy.postEvent('web_app_open_popup', JSON.stringify({ message: 'Restart the PC?', buttons: [{ id: 'yes', type: 'destructive', text: 'Restart' }, { type: 'cancel' }] }));
  });
  await now.page.getByText('Restart the PC?').waitFor();
  await now.page.getByRole('button', { name: 'Restart', exact: true }).click();
  await now.page.waitForFunction(() => window.got.length === 1);
  assert.deepEqual(await now.page.evaluate(() => window.got), [['popup_closed', { button_id: 'yes' }]]);
  assert.equal(await now.page.locator('dialog').count(), 0);
});

test('a client of Telegram says its safe areas and draws its back button and main button', async (t) => {
  const now = await on(t, { door: 'tg', frame: 'ios' });
  assert.match(await now.page.evaluate(() => navigator.userAgent), /iPhone/);
  assert.match(now.page.url(), /tgWebAppPlatform=ios/);
  assert.deepEqual(await heard(now, 'web_app_request_safe_area'), ['safe_area_changed', { top: 47, bottom: 34, left: 0, right: 0 }]);
  assert.deepEqual(await heard(now, 'web_app_setup_main_button', { is_visible: true, text: 'Set it' }), ['content_safe_area_changed', { top: 46, bottom: 66, left: 0, right: 0 }]);
  await now.page.getByRole('button', { name: 'Set it' }).waitFor();
  await heard(now, 'web_app_request_theme');
  await now.page.evaluate(() => window.TelegramWebviewProxy.postEvent('web_app_setup_back_button', '{"is_visible":true}'));
  await now.page.getByRole('button', { name: '‹ Back' }).waitFor();
});

test('a scene that says nothing of how it is set up is measured too', async () => {
  const { atSizes } = await import('./atsizes.mjs');
  const { looks, wrong } = await atSizes(dist, { name: 'bare', scene: {}, sizes: [{ width: 390, height: 844 }], touch: true });
  assert.deepEqual([looks, [...wrong.keys()].filter((what) => what.startsWith('could not'))], [1, []]);
});

test('a window of Desktop is narrow, and a client that nobody has is no picture', async (t) => {
  const now = await on(t, { door: 'tg', frame: 'tdesktop' });
  assert.deepEqual(now.page.viewportSize(), { width: 384, height: 660 });
  await assert.rejects(stage({ dist, frame: 'webx' }), /there is no client "webx"/);
});

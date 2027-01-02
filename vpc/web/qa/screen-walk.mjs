// What the live screen sends to the PC for a finger and a mouse in the built page: place, button and key, not only that
// something came. The presses of press.mjs see the actions; what goes over `/ws/screen` is read here.
//   node qa/screen-walk.mjs
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { scenes } from '../src/areas/screen/scenes.mjs';
import { endStages, stage } from '../scripts/stage.mjs';
import { build, openScene } from './world.mjs';

/** Keeps what the page sends over `/ws/screen` from now on. */
const listen = (page) => page.evaluate(() => {
  const send = window.WebSocket.prototype.send;
  window.told = [];
  window.WebSocket.prototype.send = function sends(data) {
    if (typeof data === 'string' && String(this.url).endsWith('/ws/screen')) window.told.push(JSON.parse(data));
    return send.call(this, data);
  };
});
/** What was sent since the last look, without the words that only say "still here" or "seen". */
const told = async (page, wait = 450) => {
  await page.waitForTimeout(wait);
  return page.evaluate(() => window.told.splice(0).filter(({ t }) => !['ping', 'ack'].includes(t)));
};

let dist;
async function walk(scene, size, work) {
  const shown = await openScene(stage, dist, scenes.find((one) => one.name === scene), { size });
  try {
    await listen(shown.page);
    await told(shown.page);
    await work(shown.page);
    assert.deepEqual(shown.errors, [], `${scene}: a line in the console`);
    console.log(`ok ${scene} (${size})`);
  } finally {
    await shown.close();
  }
}

const boxOf = (page, locator) => locator.boundingBox();
const picture = (page) => page.getByRole('img', { name: /, live$/ });
const near = (got, x, y, what) => assert.ok(Math.abs(got.x - x) < 0.01 && Math.abs(got.y - y) < 0.01, `${what}: ${JSON.stringify(got)} is not at ${x}, ${y}`);
const buttons = (list) => list.filter(({ t }) => t === 'btn').map(({ b, down }) => `${b}${down ? 'v' : '^'}`).join(' ');

/** Fingers as a phone says them: each step holds the places of all fingers. */
async function touch(page, steps, rest = 30) {
  const cdp = await page.context().newCDPSession(page);
  const say = (type, touchPoints) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: touchPoints.map((one, id) => ({ ...one, id })) });
  await say('touchStart', steps[0]);
  for (const step of steps.slice(1)) {
    await page.waitForTimeout(rest);
    await say('touchMove', step);
  }
  await page.waitForTimeout(rest);
  await say('touchEnd', []);
  await cdp.detach();
}

const COMPUTER_MOUSE = async (page) => {
  const box = await boxOf(page, picture(page));
  const at = (x, y) => [box.x + box.width * x, box.y + box.height * y];
  await page.mouse.move(...at(0.2, 0.3));
  await page.mouse.down();
  await page.mouse.move(...at(0.4, 0.4), { steps: 5 });
  await page.mouse.move(...at(0.6, 0.7), { steps: 5 });
  await page.mouse.up();
  const drag = await told(page);
  assert.equal(buttons(drag), '0v 0^', 'a drag is one press and one release');
  const down = drag.findIndex(({ t }) => t === 'btn');
  const up = drag.findLastIndex(({ t }) => t === 'btn');
  near(drag.slice(0, down).findLast(({ t }) => t === 'mv'), 0.2, 0.3, 'where the drag begins');
  near(drag.slice(down, up).findLast(({ t }) => t === 'mv'), 0.6, 0.7, 'where the drag ends');
  for (const [button, b] of [['middle', 1], ['right', 2]]) {
    await page.mouse.click(...at(0.8, 0.2), { button });
    const click = await told(page);
    assert.equal(buttons(click), `${b}v ${b}^`, button);
    near(click.find(({ t }) => t === 'mv') ?? { x: 0.8, y: 0.2 }, 0.8, 0.2, `${button} click`);
  }
  await page.mouse.wheel(0, 120);
  const wheel = (await told(page)).filter(({ t }) => t === 'wheel');
  assert.ok(wheel.length && wheel.every(({ dy, dx, unit }) => dy > 0 && !dx && unit === 'px'), JSON.stringify(wheel));
};

const PHONE_FINGERS = async (page) => {
  const area = await boxOf(page, page.getByRole('group', { name: 'Mouse area' }));
  const [x, y] = [area.x + area.width / 2 - 60, area.y + area.height / 2];
  await touch(page, [[{ x, y }], [{ x: x + 30, y }], [{ x: x + 60, y }], [{ x: x + 90, y }]]);
  const moved = await told(page);
  assert.ok(moved.length && moved.every(({ t }) => t === 'mv'), `one finger only moves: ${JSON.stringify(moved)}`);
  // The pointer starts where the PC last had it, which no message says: what counts is that it goes on to the right and nowhere else.
  const [first, last] = [moved[0], moved.at(-1)];
  assert.ok(last.x > first.x && moved.every((one) => Math.abs(one.y - first.y) < 0.02), `to the right only: ${JSON.stringify(moved)}`);
  await touch(page, [[{ x, y }]]);
  const tap = await told(page);
  assert.equal(buttons(tap), '0v 0^', 'a tap clicks');
  near(tap.find(({ t }) => t === 'mv') ?? last, last.x, last.y, 'a tap clicks where the pointer is');
  await page.waitForTimeout(500);
  await touch(page, [[{ x, y }]]);                                   // a tap, then hold and move: that drags
  await touch(page, [[{ x, y }], [{ x: x + 20, y: y + 10 }], [{ x: x + 40, y: y + 20 }]]);
  const drag = await told(page);
  assert.equal(buttons(drag), '0v 0^', `tap, hold and move is one press: ${JSON.stringify(drag)}`);
  await page.waitForTimeout(500);
  await touch(page, [[{ x, y }]], 800);
  assert.equal(buttons(await told(page)), '2v 2^', 'holding still is a right click');
  await touch(page, [[{ x, y }, { x: x + 60, y }]]);
  assert.equal(buttons(await told(page)), '2v 2^', 'a tap with two fingers is a right click');
  await touch(page, [[{ x, y }, { x: x + 60, y }, { x: x + 120, y }]]);
  assert.equal(buttons(await told(page)), '1v 1^', 'a tap with three fingers is a middle click');
  await touch(page, [0, 20, 40, 60].map((dy) => [{ x, y: y + dy }, { x: x + 60, y: y + dy }]));
  const scroll = await told(page);
  assert.ok(scroll.some(({ t, dy }) => t === 'wheel' && dy !== 0) && !buttons(scroll), `two fingers scroll: ${JSON.stringify(scroll)}`);
  // The two buttons under the area, and the left one held while a finger moves.
  await page.getByRole('button', { name: 'Right mouse button' }).tap();
  assert.equal(buttons(await told(page)), '2v 2^');
  await page.getByRole('button', { name: 'Drag', exact: true }).tap();
  assert.equal(buttons(await told(page)), '0v', 'Drag holds the left button');
  await touch(page, [[{ x, y }], [{ x: x + 30, y }]]);
  assert.equal(buttons(await told(page)), '', 'a move while it holds sends no other button');
  await page.getByRole('button', { name: 'Drag', exact: true }).tap();
  assert.equal(buttons(await told(page)), '0^');
  // The edge of the mouse area to both ends and the middle: it changes nothing at the PC but the size of the picture.
  const edge = page.getByRole('separator', { name: 'Size of the mouse area' });
  const view = page.viewportSize();
  const drag2 = async (to) => {
    const box = await boxOf(page, edge);
    await touch(page, [[{ x: box.x + box.width / 2, y: box.y + box.height / 2 }], [{ x: box.x + box.width / 2, y: to }]]);
    await page.waitForTimeout(300);
    return Number(await edge.getAttribute('aria-valuenow'));
  };
  assert.equal(await drag2(2), 80, 'to the top');
  assert.equal(await drag2(view.height - 2), 0, 'to the bottom');
  const whole = await boxOf(page, page.locator('[data-area]').first());
  assert.equal(await drag2(whole.y + whole.height / 2), 50, 'to the middle');
  assert.deepEqual((await told(page)).filter(({ t }) => !['rate', 'mv'].includes(t)), [], 'the edge presses nothing');
};

const PHONE_KEYS = async (page) => {
  await page.getByRole('button', { name: 'Keyboard', exact: true }).tap();
  await told(page);
  const tap = async (name) => { await page.getByRole('button', { name, exact: true }).first().tap(); };
  const key = async (name, code, mods) => {
    await tap(name);
    assert.deepEqual(await told(page, 120), [{ t: 'tap', code, ...(mods ? { mods } : {}) }], name);
  };
  for (const [name, code] of [['Esc', 'Escape'], ['Tab', 'Tab'], ['Left', 'ArrowLeft'], ['Up', 'ArrowUp'], ['Down', 'ArrowDown'], ['Right', 'ArrowRight']]) await key(name, code);
  for (const [name, mod] of [['Ctrl', 'ControlLeft'], ['Alt', 'AltLeft'], ['Super', 'MetaLeft'], ['Shift', 'ShiftLeft']]) {
    await tap(name);
    assert.deepEqual(await told(page, 120), [], `${name} waits for the next key`);
    await key('Tab', 'Tab', [mod]);
    await tap(name);
    await tap(name);
    assert.deepEqual(await told(page, 120), [{ t: 'key', code: mod, down: true }], `${name} twice holds it`);
    await tap(name);
    assert.deepEqual(await told(page, 120), [{ t: 'key', code: mod, down: false }], `${name} a third time lets go`);
  }
  await tap('More keys');
  for (const letter of ['C', 'V', 'X', 'Z', 'A', 'S', 'F']) await key(`Ctrl+${letter}`, `Key${letter}`, ['ControlLeft']);
  for (let n = 1; n <= 12; n += 1) await key(`F${n}`, `F${n}`);
  for (const code of ['Home', 'End', 'PageUp', 'PageDown', 'Insert', 'Delete']) await key(code.replace('Page', 'Page '), code);
  await page.keyboard.insertText('héllo ಕ');
  assert.deepEqual(await told(page), [{ t: 'text', s: 'héllo ಕ' }]);
  await page.keyboard.press('Backspace');
  await page.keyboard.press('Enter');
  assert.deepEqual(await told(page), [{ t: 'tap', code: 'Backspace' }, { t: 'tap', code: 'Enter' }]);
  // Held keys go up when the keyboard goes.
  await tap('Ctrl');
  await tap('Ctrl');
  await tap('Close the keyboard');
  const closed = await told(page);
  assert.ok(closed.some(({ t }) => t === 'release'), `closing the keyboard lets go: ${JSON.stringify(closed)}`);
  await page.getByRole('button', { name: 'Keys', exact: true }).tap();
  for (const [name, code, mods] of [['Alt+Tab', 'Tab', ['AltLeft']], ['Super', 'MetaLeft'], ['Ctrl+Alt+Del', 'Delete', ['ControlLeft', 'AltLeft']],
    ['Ctrl+W', 'KeyW', ['ControlLeft']], ['Ctrl+Alt+T', 'KeyT', ['ControlLeft', 'AltLeft']], ['Print screen', 'PrintScreen']]) {
    await key(name, code, mods);
    await page.getByRole('button', { name: 'Keys', exact: true }).tap();       // a key closes the sheet
  }
};

const PHONE_REST = async (page) => {
  const more = async () => { await page.getByRole('button', { name: 'More', exact: true }).tap(); };
  await more();
  await page.getByRole('tab', { name: 'Sharp text' }).tap();
  assert.deepEqual(await told(page), [{ t: 'rate', maxw: 1920, fps: 15, kbit: 4000 }]);
  await page.getByRole('tab', { name: 'Smooth' }).tap();
  assert.deepEqual(await told(page), [{ t: 'rate', maxw: 1280, fps: 30, kbit: 1500 }]);
  await page.keyboard.press('Escape');
  await page.evaluate(() => { Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' }); document.dispatchEvent(new Event('visibilitychange')); });
  assert.ok((await told(page)).some(({ t }) => t === 'pause'), 'hidden: the PC stops');
  await page.evaluate(() => { Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' }); document.dispatchEvent(new Event('visibilitychange')); });
  assert.ok((await told(page)).some(({ t }) => t === 'resume'), 'back: the PC goes on');
};

const LOOK_ONLY = async (page) => {
  await page.getByRole('button', { name: 'Take control' }).tap();
  assert.deepEqual(await told(page), [{ t: 'take_control' }]);
};

const SHARED_MORE = async (page) => {
  await page.getByRole('switch', { name: 'Only look' }).tap();
  assert.deepEqual(await told(page), [{ t: 'give_control' }]);
};

dist = await build(mkdtempSync(join(tmpdir(), 'vpc-walk-')));
try {
  await walk('desk-typing', 'desk', COMPUTER_MOUSE);
  await walk('live', 'phone', PHONE_FINGERS);
  await walk('live', 'phone', PHONE_KEYS);
  await walk('live', 'phone', PHONE_REST);
  await walk('view-only', 'phone', LOOK_ONLY);
  await walk('more-girni', 'phone', SHARED_MORE);
} finally {
  await endStages();
  rmSync(dist, { recursive: true, force: true });
}

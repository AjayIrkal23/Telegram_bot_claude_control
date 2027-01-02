import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { Surface } from '../picture/surface.ts';
import { fakeDirects, fakeEngines, FakeSocket, place, point } from '../testing/fakes.ts';
import { Viewer } from '../viewer.ts';
import { bindButton } from './bind.ts';
import { Hands } from './hands.ts';

/** The direct path refuses to send before it has said that it is closing, in the very moment of a press. */
beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

async function onTheDirectPath() {
  const sock = new FakeSocket();
  const directs = fakeDirects();
  let hands!: Hands;
  const viewer = new Viewer('DP-4', {
    open: async () => ({ ticket: 'T' }), socket: () => sock.as(), direct: directs.open, rate: () => ({ maxw: 1280, fps: 30, kbit: 1500 }),
    paint: () => {}, pointer: () => {}, held: () => hands.held.any, release: () => hands.release(), forget: () => hands.forget(), warn: () => {},
    codecs: async () => ['jpeg'], engine: fakeEngines().open,
  });
  const [box, canvas, mark, left] = ['div', 'canvas', 'span', 'button'].map((tag) => document.createElement(tag));
  document.body.replaceChildren(left);
  place(box, 0, 0, 400, 300);
  const surface = new Surface({ box, canvas, mark }, { w: 1920, h: 1080 }, () => {});
  hands = new Hands({ surface, field: document.createElement('textarea'), sink: viewer, full: () => viewer.full, mode: () => 'trackpad', cmdIsCtrl: () => false, paste: () => {}, changed: () => {} });
  bindButton(left, hands, 0);
  await viewer.start();
  sock.open();
  directs.made[0].open();
  sock.say({ t: 'path', via: 'direct' });
  await vi.advanceTimersByTimeAsync(2000);
  directs.made[0].breaks = true;
  return { sock, hands, left, stop: () => { viewer.stop(); hands.stop(); surface.stop(); } };
}
type Table = Awaited<ReturnType<typeof onTheDirectPath>>;

test.each([
  ['a tap', (t: Table) => { t.hands.gestures.start(1, 50, 50, performance.now()); t.hands.gestures.end(1, performance.now() + 50); }],
  ['[Left], pressed and let go', (t: Table) => { point(t.left, 'pointerdown', 5, 5); point(t.left, 'pointerup', 5, 5); }],
  ['the drag lock', (t: Table) => { t.hands.clicks.lock(true); }],
])('%s into a path that just broke: nothing goes down after "release"', async (_name, press) => {
  const table = await onTheDirectPath();
  press(table);
  await vi.advanceTimersByTimeAsync(1500);
  expect(table.sock.input).toContainEqual({ t: 'release' });
  expect(table.sock.input.filter(({ t }) => t === 'btn')).toEqual([]);
  expect([table.hands.held.any, table.hands.clicks.locked]).toEqual([false, false]);
  table.stop();
});

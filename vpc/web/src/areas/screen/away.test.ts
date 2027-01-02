import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { onAway } from './away.ts';
import { fakeEngines, FakeSocket } from './testing/fakes.ts';
import { Viewer } from './viewer.ts';

/** Hidden at a moment when there is no picture to pause. */
let sockets: FakeSocket[];
let answers: (() => void)[];
let viewer: Viewer;
beforeEach(() => {
  vi.useFakeTimers();
  [sockets, answers] = [[], []];
  viewer = new Viewer('DP-4', {
    open: () => new Promise((done) => { answers.push(() => done({ ticket: 'T' })); }),
    socket: () => { const one = new FakeSocket(); sockets.push(one); return one.as(); },
    direct: null, rate: () => ({ maxw: 1280, fps: 30, kbit: 1500 }), paint: () => {}, pointer: () => {}, held: () => false, release: () => {}, forget: () => {}, warn: () => {},
    codecs: async () => ['jpeg'], engine: fakeEngines().open,
  });
});
afterEach(() => viewer.stop());

const settle = () => vi.advanceTimersByTimeAsync(0);
const start = async () => { void viewer.start(); await settle(); };
const answer = async () => { answers.at(-1)!(); await settle(); };

test('who starts to listen while nobody looks is told at once', () => {
  Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true });
  const told: boolean[] = [];
  onAway((away) => told.push(away))();
  delete (document as { visibilityState?: string }).visibilityState;
  expect(told).toEqual([true]);
});

test('while it is being opened: nothing streams behind his back, and on his return it is asked again', async () => {
  await start();
  viewer.away(true);
  await answer();
  expect(sockets).toEqual([]);
  viewer.away(false);
  await settle();
  await answer();
  expect(answers).toHaveLength(2);
  expect(sockets).toHaveLength(1);
});

test('while the socket is still opening: it is closed, for nothing could be said on it', async () => {
  await start();
  await answer();
  viewer.away(true);
  expect(sockets[0].readyState).toBe(3);
  viewer.away(false);
  await settle();
  await answer();
  expect(sockets).toHaveLength(2);
});

test('what starts it anew while it is hidden leaves no picture that only looks live', async () => {
  await start();
  await answer();
  sockets[0].open();
  sockets[0].picture(1);
  expect(viewer.get().phase).toBe('live');
  viewer.away(true);
  await start();                                                            // his unlock ran out meanwhile
  expect(viewer.get().phase).toBe('connecting');
  viewer.away(false);
  await settle();
  await answer();
  expect(sockets).toHaveLength(2);
});

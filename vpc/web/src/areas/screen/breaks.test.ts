import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { fakeEngines, FakeSocket } from './testing/fakes.ts';
import { Viewer } from './viewer.ts';

/** Breaks that come one after the other, or late: how often it comes back by itself, and what it says when it does not. */
let sockets: FakeSocket[];
let refuse: VpcError | null;
let asked: number;
let viewer: Viewer;
beforeEach(() => {
  vi.useFakeTimers();
  [sockets, refuse, asked] = [[], null, 0];
  viewer = new Viewer('DP-4', {
    open: async () => { asked += 1; if (refuse) throw refuse; return { ticket: 'T' }; },
    socket: () => { const one = new FakeSocket(); sockets.push(one); return one.as(); },
    direct: null, rate: () => ({ maxw: 1280, fps: 30, kbit: 1500 }), paint: () => {}, pointer: () => {}, held: () => false, release: () => {}, forget: () => {}, warn: () => {},
    codecs: async () => ['jpeg'], engine: fakeEngines().open,
  });
});
afterEach(() => viewer.stop());

const settle = (ms = 0) => vi.advanceTimersByTimeAsync(ms);
const last = () => sockets.at(-1)!;
const live = () => { last().open(); last().picture(1); };
const busy = new VpcError('busy', '4 screens are open already. Close one first.');

/** The line breaks so often before a picture that the waits are at their longest. */
async function manyBreaks() {
  await viewer.start();
  for (let i = 0; i < 5; i += 1) { last().close(); await settle(10_000); }
}

test('breaks of long ago do not count: a picture that has run for an hour comes back when it stops', async () => {
  await manyBreaks();
  live();
  await settle(3_600_000);
  last().say({ t: 'closed', reason: 'stopped' });
  expect(viewer.get().phase).toBe('connecting');
});

test('after his tap on "Try again" it comes back by itself as often as at first', async () => {
  await manyBreaks();
  await viewer.start(true);
  live();
  last().say({ t: 'closed', reason: 'stopped' });
  expect(viewer.get().phase).toBe('connecting');
});

test('a break while he waits for the clipboard ends the wait, or [Copy from PC] would turn for ever', async () => {
  await viewer.start();
  live();
  viewer.copy();
  last().close();
  await settle(1);
  live();
  await settle(60_000);
  expect(viewer.get()).toMatchObject({ phase: 'live', clip: { asked: false, text: null } });
});

test('a socket that ends with a reason is tried a few times, then the reason is said', async () => {
  await viewer.start();
  for (let i = 0; i < 4; i += 1) {
    last().open();
    last().say({ t: 'error', code: 'not_supported', msg: 'Nobody is logged in at girni, so there is no desktop.' });
    last().close();
    await settle(10_000);
  }
  expect(viewer.get()).toMatchObject({ phase: 'over', over: 'stopped', text: 'Nobody is logged in at girni, so there is no desktop.' });
});

test('too many screens: it says so and stays with it, and opens by itself as soon as one is closed', async () => {
  refuse = busy;
  await viewer.start();
  const seen: string[] = [];
  viewer.subscribe(() => seen.push(viewer.get().phase));
  await settle(12_000);
  expect(asked).toBeGreaterThan(1);
  expect(seen, 'the words do not come and go with every try').not.toContain('connecting');
  expect(viewer.get()).toMatchObject({ phase: 'over', over: 'refused', text: busy.msg });
  refuse = null;
  await settle(6000);
  expect(sockets).toHaveLength(1);
  live();
  expect(viewer.get().phase).toBe('live');
});

test('hidden while it waits for a free place: nothing is asked, and on his return it is', async () => {
  refuse = busy;
  await viewer.start();
  viewer.away(true);
  await settle(60_000);
  expect(asked).toBe(1);
  refuse = null;
  viewer.away(false);
  await settle(6000);
  expect(sockets).toHaveLength(1);
});

test('hidden just while it asks for the free place: the ticket is not used, or the PC would send for nobody', async () => {
  let answer = () => {};
  refuse = busy;
  viewer = new Viewer('DP-4', {
    open: async () => { if (refuse) throw refuse; await new Promise<void>((done) => { answer = done; }); return { ticket: 'T' }; },
    socket: () => { const one = new FakeSocket(); sockets.push(one); return one.as(); },
    direct: null, rate: () => ({ maxw: 1280, fps: 30, kbit: 1500 }), paint: () => {}, pointer: () => {}, held: () => false, release: () => {}, forget: () => {}, warn: () => {},
    codecs: async () => ['jpeg'], engine: fakeEngines().open,
  });
  await viewer.start();
  refuse = null;
  await settle(5000);
  viewer.away(true);
  answer();
  await settle();
  expect(sockets).toEqual([]);
  viewer.away(false);
  await settle();
  answer();
  await settle();
  expect(sockets).toHaveLength(1);
});

import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { fakeEngines, FakeSocket } from './testing/fakes.ts';
import type { FromPc } from './types/wire.ts';
import { Viewer, type ViewerNeed } from './viewer.ts';

/** Opening, breaking and coming back (the states of ui-screen.md 1). */
let sockets: FakeSocket[];
let asked: { args: any; asked: boolean }[];
let refuse: VpcError | null;
let calls: string[];
let viewer: Viewer;
let codecs: string[];
const need = (more: Partial<ViewerNeed> = {}): ViewerNeed => ({
  open: async (args, byHim) => { asked.push({ args, asked: byHim }); if (refuse) throw refuse; return { ticket: 'T' }; },
  socket: () => { const one = new FakeSocket(); sockets.push(one); return one.as(); },
  direct: null, rate: () => ({ maxw: 1280, fps: 30, kbit: 1500 }), paint: () => calls.push('paint'), pointer: () => {},
  held: () => false, release: () => { calls.push('release'); viewer.send({ t: 'release' }); }, forget: () => calls.push('forget'), warn: (text) => calls.push(text),
  codecs: async () => codecs, engine: fakeEngines().open, ...more,
});
beforeEach(() => {
  vi.useFakeTimers();
  [sockets, asked, refuse, calls, codecs] = [[], [], null, [], ['vp8', 'jpeg']];
  viewer = new Viewer('DP-4', need());
});
afterEach(() => viewer.stop());

const settle = (ms = 0) => vi.advanceTimersByTimeAsync(ms);
const last = () => sockets.at(-1)!;
const kinds = () => last().input.map(({ t }) => t);
async function live() {
  await viewer.start();
  last().open();
  last().say({ t: 'video', codec: 'jpeg', w: 1280, h: 720, monitor: 'DP-4', cursor: 'client' });
  last().picture(1);
}

test('it asks for the monitor with what this browser can decode, and is live with the first picture', async () => {
  await viewer.start();
  expect(asked).toEqual([{ args: { monitor: 'DP-4', codecs: ['vp8', 'jpeg'], maxw: 1280, fps: 30, kbit: 1500, audio: false, rtc: false }, asked: false }]);
  expect(viewer.get().phase).toBe('connecting');
  last().open();
  last().picture(1);
  expect(viewer.get().phase).toBe('live');
  expect(last().sent).toEqual([{ t: 'ack', seq: 1 }]);
});

test('hidden: everything is let go before the pause, and on return the picture comes anew', async () => {
  await live();
  viewer.away(true);
  expect(kinds()).toEqual(['release', 'pause']);
  viewer.away(true);
  viewer.away(false);
  expect(kinds()).toEqual(['release', 'pause', 'resume']);
  last().picture(2);
  await settle(20_000);
  expect(sockets).toHaveLength(1);
});

test('a phone that slept has a socket that only looks open: without a word after the return it opens a new one', async () => {
  await live();
  viewer.away(true);
  viewer.away(false);
  await settle(3900);
  expect(sockets).toHaveLength(1);
  await settle(200);
  expect(sockets).toHaveLength(2);
});

test('what breaks while the app is hidden waits for his return', async () => {
  await live();
  viewer.away(true);
  last().close();
  await settle(60_000);
  expect(sockets).toHaveLength(1);
  viewer.away(false);
  await settle();
  expect(sockets).toHaveLength(2);
});

test('after a break it comes back at once, then slower, and the PC lets go of the keys by itself', async () => {
  await live();
  last().close();
  expect(calls).toContain('forget');
  expect(viewer.get().phase).toBe('connecting');
  await settle(1);
  expect(sockets).toHaveLength(2);
  last().close();
  await settle(900);
  expect(sockets).toHaveLength(2);
  await settle(200);
  expect(sockets).toHaveLength(3);
});

test('each end of the PC becomes its own state', async () => {
  for (const reason of ['locked', 'logout'] as const) {
    await live();
    last().say({ t: 'closed', reason });
    expect(viewer.get()).toMatchObject({ phase: 'over', over: reason });
    await settle(60_000);
    expect(viewer.get().phase, 'it waits for him').toBe('over');
  }
});

test('another layout opens it again by itself; when the monitor is really gone, that is said', async () => {
  await live();
  last().say({ t: 'closed', reason: 'monitor_gone' });
  expect(viewer.get().phase).toBe('connecting');
  refuse = new VpcError('not_found', 'This monitor is not connected any more.');
  await settle(700);
  expect(viewer.get()).toMatchObject({ phase: 'over', over: 'monitor_gone', text: 'This monitor is not connected any more.' });
});

test('a picture that stops comes back a few times, then he decides, with the reason of the PC', async () => {
  for (let i = 0; i < 3; i += 1) {
    await live();
    last().say({ t: 'error', code: 'not_supported', msg: 'No encoder.' });
    last().say({ t: 'closed', reason: 'stopped' });
    expect(viewer.get().phase).toBe('connecting');
  }
  await live();
  last().say({ t: 'error', code: 'not_supported', msg: 'No encoder.' });
  last().say({ t: 'closed', reason: 'stopped' });
  expect(viewer.get()).toMatchObject({ phase: 'over', over: 'stopped', text: 'No encoder.' });
});

test('what the PC answers to the opening', async () => {
  const cases: [string, string, string][] = [['locked', 'over', 'app_locked'], ['cancelled', 'over', 'app_locked'], ['busy', 'over', 'refused'], ['not_supported', 'over', 'logout']];
  for (const [code, phase, over] of cases) {
    refuse = new VpcError(code, 'why');
    await viewer.start();
    expect(viewer.get(), code).toMatchObject({ phase, over });
  }
  refuse = new VpcError('offline', '');
  await viewer.start();
  expect(viewer.get().phase).toBe('connecting');
  refuse = null;
  await settle(20_000);
  expect(sockets).toHaveLength(1);
  codecs = [];
  await viewer.start(true);
  expect(viewer.get().over).toBe('no_codec');
});

test('an answer that comes after he has gone opens nothing', async () => {
  const opening = viewer.start();
  viewer.stop();
  await opening;
  await settle();
  expect(sockets).toEqual([]);
  expect(asked).toEqual([]);

  let answer = (_: { ticket: string }) => {};
  viewer = new Viewer('DP-4', need({ open: () => new Promise((done) => { answer = done; }) }));
  const late = viewer.start();
  await settle();                                                           // now the PC has been asked
  viewer.stop();
  answer({ ticket: 'T' });
  await late;
  expect(sockets).toEqual([]);
});

test('who controls, who types there, and the clipboard', async () => {
  await live();
  const say = (message: FromPc) => last().say(message);
  say({ t: 'control', granted: false, reason: 'face_guard' });
  expect(viewer.get().control).toBe('face_guard');
  expect(calls).toContain('forget');
  say({ t: 'control', granted: true, reason: null });
  say({ t: 'presence', local_input: true, idle_s: 0, locked: false });
  expect(viewer.get()).toMatchObject({ control: null, others: true });
  viewer.copy();
  expect(viewer.get().clip).toEqual({ asked: true, text: null });
  say({ t: 'clip', text: 'hello' });
  expect(viewer.get().clip).toEqual({ asked: false, text: 'hello' });
  viewer.copy();
  await settle(4100);
  expect(viewer.get().clip).toEqual({ asked: false, text: null });
});

test('sound starts with his tap, is off after every opening, and ends when the PC has none', async () => {
  const played: number[] = [];
  let closed = 0;
  viewer = new Viewer('DP-4', need({ player: () => ({ put: (data) => played.push(data[0]), close: () => { closed += 1; } }) }));
  await live();
  last().picture(1, { kind: 2, body: [7] });
  viewer.listen(true);
  expect(last().sent.at(-1)).toEqual({ t: 'audio', on: true });
  last().picture(2, { kind: 2, body: [8] });
  last().picture(2, { kind: 2, body: [8] });
  expect(played).toEqual([8]);
  last().close();
  await settle(1);
  expect(closed).toBe(1);
  expect(viewer.get().listening).toBe(false);
  last().open();
  viewer.listen(true);
  last().say({ t: 'error', code: 'no_sound', msg: 'No output.' });
  expect(viewer.get().listening).toBe(false);
  expect(calls).toContain('No output.');
});

test('what he changes while it is opening is said with the first picture', async () => {
  let kbit = 1500;
  viewer = new Viewer('DP-4', need({ rate: () => ({ maxw: 1280, fps: 30, kbit }) }));
  await viewer.start();
  kbit = 4000;                                                              // "Sharp text" before there is a line
  last().open();
  last().picture(1);
  expect(last().input).toEqual([{ t: 'rate', maxw: 1280, fps: 30, kbit: 4000 }]);
});

test('sound that this app cannot play is said, not only switched off', async () => {
  let failed = () => {};
  viewer = new Viewer('DP-4', need({ player: (on) => { failed = on; return { put: () => {}, close: () => {} }; } }));
  await live();
  viewer.listen(true);
  failed();
  expect(viewer.get().listening).toBe(false);
  expect(calls).toEqual(['paint', 'This app cannot play the sound.']);
  viewer.stop();
  calls.length = 0;
  viewer = new Viewer('DP-4', need({ player: () => { throw new Error('NotSupportedError'); } }));
  await live();
  viewer.listen(true);
  expect(viewer.get().listening).toBe(false);
  expect(calls).toContain('This app cannot play the sound.');
});

test('leaving says release before the line closes', async () => {
  await live();
  viewer.stop();
  expect(kinds().at(-1)).toBe('release');
  expect(last().readyState).toBe(3);
});

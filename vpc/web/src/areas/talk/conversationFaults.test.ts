import { fireEvent } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { VpcError } from '../../core/net/error.ts';
import { start } from './conversation.ts';
import { leave, world } from './conversationWorld.ts';
import { pack } from './line/wire.ts';

afterEach(leave);

test.each([
  ['AudioContext', 'The sound of this device cannot be started.'],
  ['AudioWorkletNode', 'This device cannot send your voice.'],
])('an %s that cannot be made ends it with its own text, and the PC is not asked', async (part, msg) => {
  const to = world();
  vi.stubGlobal(part, class { constructor() { throw new Error(part); } });
  await to.run(() => void start(to.link));
  await to.tick();
  expect(to.now).toMatchObject({ step: 'over', over: expect.objectContaining({ msg }) });
  expect([to.asked, to.sound.streams[0].track.readyState]).toEqual([[], 'ended']);
});

test.each([
  ['encoder', 'This device cannot send your voice.', () => {
    const Encoder = AudioEncoder;
    vi.stubGlobal('AudioEncoder', class extends Encoder {
      constructor(init: AudioEncoderInit) { super(init); this.encode = () => init.error(new DOMException('broken')); }
    });
  }],
  ['decoder', 'This app cannot play the sound.', () => {
    const Decoder = AudioDecoder;
    vi.stubGlobal('AudioDecoder', class extends Decoder {
      constructor(init: AudioDecoderInit) { super(init); this.decode = () => init.error(new DOMException('broken')); }
    });
  }],
])('an %s that breaks in a conversation ends it with its own text', async (_part, msg, breakIt) => {
  const to = world();
  breakIt();
  await to.call();
  await to.state('open');
  await to.run(() => { to.sound.speak(); to.socket().voice(pack(1, [new Uint8Array([1])])); });
  expect(to.now).toMatchObject({ step: 'over', over: expect.objectContaining({ msg }) });
  expect(to.sound.streams[0].track.readyState).toBe('ended');
});

const opened = async (answer?: Parameters<typeof world>[0]) => {
  const to = world(answer);
  await to.call();
  await to.state('open');
  return to;
};
const touch = () => fireEvent.pointerDown(window);
const here = (to: ReturnType<typeof world>) => to.socket().said.filter(({ t }) => t === 'here').length;
/** The PC goes on saying something, else 8 s of silence would end the line. */
const talking = async (to: ReturnType<typeof world>, ms: number) => {
  for (let past = 0; past < ms; past += 5000) { await to.tick(5000); await to.state('open'); }
};

test('8 s without a word of the PC take a new ticket, and 30 s end it; "Talk again" is his own tap', async () => {
  let dead = false;
  const to = await opened((args) => { if (args.again && dead) throw new VpcError('offline', 'mercy is not connected.'); return undefined; });
  await to.tick(7000);
  expect(to.sockets).toBe(1);
  dead = true;
  await to.tick(1000);
  expect([to.now.step, to.asked.length, to.asked.at(-1).again]).toEqual(['waiting', 2, true]);
  await to.tick(6000);
  expect(to.asked.length).toBe(4);                          // one every 3 s
  await to.tick(24_000);
  expect(to.now).toMatchObject({ step: 'over', over: 'lost' });
  const tried = to.asked.length;
  await to.tick(10_000);
  expect(to.asked.length).toBe(tried);
  dead = false;
  await to.run(() => void start(to.link));
  await to.tick();
  expect(to.asked.at(-1)).toEqual({ rtc: false });
});

test('a new line that the PC answers goes on for good, and `ended_here` on it ends the conversation', async () => {
  const to = await opened();
  await to.run(() => to.socket().end(1006));
  await to.tick();
  await to.open();
  await to.state('ringing', { since: 200 });
  expect([to.now.step, to.now.since, to.sockets]).toEqual(['ringing', 100, 2]);
  await talking(to, 40_000);
  expect(to.now.step).toBe('open');
  await to.run(() => to.socket().end(1006));
  await to.tick();
  await to.open();
  await to.say({ t: 'closed', reason: 'ended_here' });
  expect(to.now).toMatchObject({ step: 'over', over: 'ended_here' });
});

test('a socket lost while the app is away takes no ticket before the return', async () => {
  const to = await opened();
  await to.visible(false);
  await to.run(() => to.socket().end(1006));
  await to.tick(40_000);
  expect([to.asked.length, to.now.step]).toEqual([1, 'paused']);
  await to.visible(true);
  expect([to.asked.length, to.asked.at(-1).again, to.now.step]).toEqual([2, true, 'waiting']);
});

test('a socket that was still opening when the app went away is dropped: it would not hear `pause`', async () => {
  const to = world();
  await to.run(() => void start(to.link));
  await to.tick();
  await to.visible(false);
  expect(to.socket().readyState).toBe(3);
  await to.tick(5000);
  await to.visible(true);
  expect([to.sockets, to.asked.at(-1).again]).toEqual([2, true]);
});

test('a locked PC at a new ticket ends it and asks nothing', async () => {
  const to = await opened((args) => { if (args.again) throw new VpcError('locked', 'mercy is locked.'); return undefined; });
  await to.run(() => to.socket().end(1006));
  await to.tick();
  expect(to.now).toMatchObject({ step: 'over', over: expect.objectContaining({ code: 'locked' }) });
});

test.each(['not_done', 'unknown_end'])('a new ticket whose answer got lost ends in %s, and is asked for again', async (code) => {
  let lose = true;
  const to = await opened((args) => {
    if (args.again && lose) { lose = false; throw new VpcError(code, 'This was not done.'); }
    return undefined;
  });
  await to.run(() => to.socket().end(1006));
  await to.tick();
  expect([to.now.step, to.sockets]).toEqual(['waiting', 1]);
  await to.tick(3000);
  await to.open();
  await to.state('open');
  expect([to.now.step, to.asked.length, to.sockets]).toEqual(['open', 3, 2]);
});

test('4001 before the PC has said a word takes a new ticket, which says itself whether the PC is locked', async () => {
  let locked = false;
  const to = world(() => { if (locked) throw new VpcError('locked', 'mercy is locked.'); return undefined; });
  await to.call();
  await to.run(() => to.socket().end(4001));                // the ticket of a session that has ended
  await to.tick();
  await to.open();
  expect([to.now.step, to.sockets, to.asked.at(-1).again]).toEqual(['waiting', 2, true]);
  locked = true;
  await to.run(() => to.socket().end(4001));
  await to.tick(3000);
  expect(to.now).toMatchObject({ step: 'over', over: expect.objectContaining({ code: 'locked' }) });
  expect(to.asked.length).toBe(3);
});

test('"Still there?" comes 14 minutes after the last `here`, also over a new line, and a touch answers it', async () => {
  const to = await opened();
  await to.run(() => { touch(); touch(); });
  expect(here(to)).toBe(1);
  await talking(to, 30_000);
  await to.run(touch);
  expect(here(to)).toBe(1);                                 // at most once a minute
  await talking(to, 40_000);
  await to.run(touch);
  expect(here(to)).toBe(2);
  await talking(to, 600_000);
  await to.run(() => to.socket().end(1006));
  await to.tick();
  await to.open();
  await talking(to, 235_000);
  expect([to.now.idle, to.sound.beeps.length]).toEqual([false, 0]);
  await talking(to, 5000);
  expect([to.now.idle, to.sound.beeps.length]).toEqual([true, 2]);
  await to.run(touch);
  expect([to.now.idle, here(to)]).toEqual([false, 1]);
});

test('a touch without a line is said on the next one', async () => {
  const to = await opened();
  await to.run(() => to.socket().end(1006));
  await to.run(touch);
  await to.tick();
  await to.open();
  expect(here(to)).toBe(0);
  await to.state('ringing');
  expect(here(to)).toBe(1);
});

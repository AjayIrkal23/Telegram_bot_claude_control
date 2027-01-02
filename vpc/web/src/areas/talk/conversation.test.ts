import { act } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import { VpcError } from '../../core/net/error.ts';
import { readClient } from '../../core/telegram/telegram.ts';
import { end, mute, start, volume } from './conversation.ts';
import { leave, world } from './conversationWorld.ts';
import { pack } from './line/wire.ts';

afterEach(() => {
  leave();
  delete (navigator as { userAgent?: string }).userAgent;
  readClient();
});

const voice = (first: number) => pack(first, [new Uint8Array([1])]);

test('in the tap itself the microphone and both audio contexts, and only then the ticket', async () => {
  const to = world();
  act(() => {
    void start(to.link, 'Ajay');
    expect(to.sound.order).toEqual(['getUserMedia', 'AudioContext', 'resume', 'AudioContext', 'resume']);
  });
  expect(to.now.step).toBe('asking');
  await to.tick();
  expect(to.sound.order.at(-1)).toBe('talk.open');
  expect(to.asked).toEqual([{ name: 'Ajay', rtc: false }]);
  expect(to.socket().url).toBe(`wss://${to.link.pc.host}/ws/talk`);
  await to.open();
  expect(to.socket().sent).toEqual([{ ticket: 'ticket 1' }]);
  expect(to.now).toMatchObject({ pc: to.link.pc.name, step: 'calling' });
  expect(to.sound.locks).toHaveLength(1);
});

test.each([['NotAllowedError', 'refused'], ['NotFoundError', 'no_microphone'], ['', 'old_browser']])('%s: the state says %s and nothing goes to the PC', async (deny, over) => {
  const to = world();
  to.sound.deny = deny;
  to.sound.supported = over !== 'old_browser';
  await to.run(() => void start(to.link));
  await to.tick();
  expect(to.now).toMatchObject({ step: 'over', over });
  expect([to.asked, to.sockets]).toEqual([[], 0]);
  expect(to.sound.contexts.map(({ state }) => state)).toEqual(['closed', 'closed']);
});

test('the voice goes both ways, and what the PC says is shown', async () => {
  const to = world();
  await to.call();
  await to.state('ringing', { since: null });
  expect(to.now.step).toBe('ringing');
  await to.state('open', { room: 'muted' });
  expect(to.now).toMatchObject({ step: 'open', room: 'muted', since: 100, weak: false });
  await to.run(() => to.sound.speak());
  expect(to.socket().packets).toHaveLength(1);
  await to.run(() => to.socket().voice(voice(1)));
  expect(to.sound.played).toHaveLength(1);
  await to.say({ t: 'volume', value: 0.6, muted: true });
  expect(to.now).toMatchObject({ volume: 0.6, speakerMuted: true });
  await to.state('open', { weak: true });
  expect(to.now.weak).toBe(true);
});

test('muting keeps one stream and one permission', async () => {
  const to = world();
  await to.call();
  await to.run(() => mute(true));
  expect([to.now.muted, to.sound.streams[0].track.enabled]).toEqual([true, false]);
  await to.run(() => mute(false));
  expect([to.now.muted, to.sound.streams[0].track.enabled, to.sound.streams.length]).toEqual([false, true, 1]);
});

test('his volume goes only while the PC is open, and once more on a new line, where numbers and weak begin anew', async () => {
  const to = world();
  await to.call();
  const volumes = () => to.socket().said.filter(({ t }) => t === 'volume');
  await to.run(() => volume(0.2));
  await to.state('ringing');
  expect([to.now.volume, volumes()]).toEqual([0.4, []]);
  await to.state('open');
  expect(volumes()).toEqual([{ t: 'volume', value: 0.4 }]);
  await to.run(() => volume(0.8));
  expect(volumes().at(-1)).toEqual({ t: 'volume', value: 0.8 });
  for (let i = 0; i < 100; i += 1) await to.run(() => to.sound.speak());
  await to.say({ t: 'heard', seq: 1, lost: 20, via: 'relay' });
  expect([to.now.weak, to.sound.configured.at(-1)!.bitrate]).toEqual([true, 16_000]);
  await to.run(() => to.socket().end(1006));
  await to.tick();
  await to.open();
  expect(to.asked.at(-1)).toEqual({ name: 'Ajay', rtc: false, again: true });
  expect([to.now.step, to.now.weak, to.sound.configured.at(-1)!.bitrate, volumes()]).toEqual(['waiting', false, 24_000, []]);
  await to.run(() => to.sound.speak());
  expect(new DataView(to.socket().packets[0].buffer).getUint32(4, true)).toBe(1);
  await to.state('open');
  expect(volumes()).toEqual([{ t: 'volume', value: 0.8 }]);
});

test('put away it pauses, says and plays nothing; back it goes on', async () => {
  const to = world();
  await to.call();
  await to.state('open');
  await to.visible(false);
  expect([to.now.step, to.socket().said.at(-1)]).toEqual(['paused', { t: 'pause' }]);
  await to.run(() => { to.sound.speak(); to.socket().voice(voice(1)); });
  await to.state('open');
  expect([to.now.step, to.socket().packets.length, to.sound.played.length]).toEqual(['paused', 0, 0]);
  await to.tick(30_000);
  await to.visible(true);
  expect(to.socket().said.at(-1)).toEqual({ t: 'resume' });
  await to.state('ringing');
  expect([to.now.step, to.sockets, to.sound.locks.length]).toEqual(['ringing', 1, 2]);
});

test('a minute in the background ends it, whether or not the PC has said so', async () => {
  const to = world();
  await to.call();
  await to.state('open');
  await to.visible(false);
  await to.tick(63_000);
  expect(to.now).toMatchObject({ step: 'over', over: 'paused' });
  expect(to.sound.streams[0].track.readyState).toBe('ended');
});

test('a track that the system took is asked for once more before `resume`, and without one it ends', async () => {
  const to = world();
  await to.call();
  await to.state('open');
  await to.visible(false);
  to.sound.streams[0].track.end();
  await to.visible(true);
  expect([to.sound.streams.length, to.socket().said.at(-1)]).toEqual([2, { t: 'resume' }]);
  await to.visible(false);
  to.sound.streams[1].track.silence(true);
  await to.visible(true);
  expect(to.socket().said.at(-1)).toEqual({ t: 'pause' });
  to.sound.deny = 'NotAllowedError';
  await to.tick(2000);
  expect(to.now).toMatchObject({ step: 'over', over: 'microphone_gone' });
  expect(to.socket().said.filter(({ t }) => t === 'resume')).toHaveLength(1);
});

test('on Android the voice of the PC goes out as a call, elsewhere not', async () => {
  const calls = async () => {
    const to = world();
    await to.call();
    const made = to.sound.order.filter((one) => one === 'call').length;
    leave();
    return made;
  };
  expect(await calls()).toBe(0);
  Object.defineProperty(navigator, 'userAgent', { value: 'Mozilla/5.0 (Linux; Android 16) Chrome/159.0 Mobile', configurable: true });
  readClient();
  expect(await calls()).toBe(1);
});

test('a second tap on the same PC changes nothing, another PC ends the first conversation', async () => {
  const to = world();
  await to.call();
  await to.state('open');
  await to.run(() => void start(to.link));
  expect([to.asked.length, to.sockets]).toEqual([1, 1]);
  const first = to.socket();
  await to.call(to.other);
  expect([first.said.at(-1), first.readyState]).toEqual([{ t: 'end' }, 3]);
  expect(to.now).toMatchObject({ pc: to.other.pc.name, step: 'calling' });
});

test.each([
  ['End', (to: ReturnType<typeof world>) => to.run(() => end()), 'ended'],
  ['the end at the PC', (to: ReturnType<typeof world>) => to.say({ t: 'closed', reason: 'ended_here' }), 'ended_here'],
  ['a device that was unplugged', (to: ReturnType<typeof world>) => to.say({ t: 'closed', reason: 'device' }), 'device'],
  ['an error of the PC', (to: ReturnType<typeof world>) => to.say({ t: 'error', code: 'busy', msg: 'The line is in use.' }), expect.any(VpcError)],
  ['the end of the unlock', (to: ReturnType<typeof world>) => to.run(() => to.socket().end(4001)), expect.objectContaining({ code: 'locked' })],
])('%s stops the microphone, closes both audio contexts and lets the screen go dark', async (_what, cause, over) => {
  const to = world();
  await to.call();
  await to.state('open');
  await cause(to);
  await to.tick(10_000);
  expect(to.now).toMatchObject({ step: 'over', over });
  expect(to.sound.streams.map(({ track }) => track.readyState)).toEqual(['ended']);
  expect(to.sound.contexts.map(({ state }) => state)).toEqual(['closed', 'closed']);
  expect(to.sound.locks.map(({ released }) => released)).toEqual([true]);
  expect([to.socket().readyState, to.sockets, to.asked.length]).toEqual([3, 1, 1]);
});

test('a refusal of the ticket ends it with what the PC said', async () => {
  const to = world(() => { throw new VpcError('busy', 'The line to mercy is in use.'); });
  await to.run(() => void start(to.link));
  await to.tick();
  expect(to.now).toMatchObject({ step: 'over', over: expect.objectContaining({ code: 'busy' }) });
  expect([to.sockets, to.sound.streams[0].track.readyState]).toEqual([0, 'ended']);
});

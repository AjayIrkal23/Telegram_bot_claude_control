import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { setActive } from '../../../core/state/visible.ts';
import { fakeSound, noSound, type Sound } from './fakes.ts';
import { canTalk, openMicrophone, type MicrophoneEvents } from './microphone.ts';

let sound: Sound;
let on: MicrophoneEvents & { packets: number; lost: ReturnType<typeof vi.fn<() => void>> };
beforeEach(() => {
  vi.useFakeTimers();
  sound = fakeSound();
  on = { packets: 0, packet: () => { on.packets += 1; }, lost: vi.fn<() => void>(), failed: () => {} };
});
afterEach(() => { setActive(true); noSound(); });

const open = async () => {
  const microphone = openMicrophone(on);
  await microphone.ready;
  return microphone;
};
const tick = (ms = 0) => vi.advanceTimersByTimeAsync(ms);

test('the permission and the sound are asked for in the call itself, with echo and noise removed', () => {
  openMicrophone(on);
  expect(sound.order).toEqual(['getUserMedia', 'AudioContext', 'resume']);
  expect(sound.wanted).toEqual([{ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } }]);
});

test('20 ms of the microphone become one Opus packet, at the rate the line wants', async () => {
  const microphone = await open();
  expect(sound.modules).toEqual([expect.stringContaining('collect.worklet')]);
  sound.speak();
  microphone.rate(16);
  microphone.rate(16);
  expect(on.packets).toBe(1);
  expect(sound.configured).toEqual([24_000, 16_000].map((bitrate) => ({ codec: 'opus', sampleRate: 48_000, numberOfChannels: 1, bitrate, opus: { frameDuration: 20_000 } })));
});

test('muting keeps the one stream and the one permission, and packets go on', async () => {
  const microphone = await open();
  microphone.mute(true);
  expect(sound.streams[0].track.enabled).toBe(false);
  sound.speak();
  expect([on.packets, sound.streams.length, sound.streams[0].track.readyState]).toEqual([1, 1, 'live']);
  microphone.mute(false);
  expect(sound.streams[0].track.enabled).toBe(true);
});

test.each([['NotAllowedError', 'refused'], ['NotFoundError', 'no_microphone']])('%s is %s', async (deny, why) => {
  sound.deny = deny;
  await expect(openMicrophone(on).ready).rejects.toBe(why);
});

test('a browser that cannot encode Opus is an old one, and lets go of the microphone', async () => {
  sound.supported = false;
  await expect(openMicrophone(on).ready).rejects.toBe('old_browser');
  expect(sound.streams[0].track.readyState).toBe('ended');
  vi.stubGlobal('AudioEncoder', undefined);
  expect(canTalk()).toBe(false);
});

test('a track that the system ends, or mutes for 2 s, is asked for once more; with nothing it is lost', async () => {
  const microphone = await open();
  microphone.mute(true);
  sound.streams[0].track.end();
  await tick();
  expect([sound.streams.length, sound.streams[1].track.enabled, on.lost.mock.calls.length]).toEqual([2, false, 0]);
  await tick(10_000);
  sound.streams[1].track.silence(true);
  await tick(1000);
  sound.streams[1].track.silence(false);
  await tick(5000);
  expect(sound.streams.length).toBe(2);
  sound.streams[1].track.silence(true);
  await tick(2000);
  expect([sound.streams.length, sound.streams[1].track.readyState]).toEqual([3, 'ended']);
  await tick(10_000);
  sound.deny = 'NotAllowedError';
  sound.streams[2].track.end();
  await tick();
  expect(on.lost).toHaveBeenCalledTimes(1);
});

test('while the app is away it waits, and asks on the way back', async () => {
  const microphone = await open();
  setActive(false);
  sound.streams[0].track.end();
  await tick(10_000);
  expect(sound.streams.length).toBe(1);
  setActive(true);
  expect(await microphone.heal()).toBe(true);
  expect(sound.streams.length).toBe(2);
  sound.streams[1].track.silence(true);
  const healed = microphone.heal();
  await tick(6000);
  expect([await healed, sound.streams.length]).toEqual([true, 3]);
});

test('a track that is taken again at once is lost, so that he is not asked over and over', async () => {
  await open();
  sound.streams[0].track.end();
  await tick();
  sound.streams[1].track.end();
  await tick();
  expect([sound.streams.length, on.lost.mock.calls.length]).toEqual([2, 1]);
});

test('the 5 s count from when the new microphone is there, however long Telegram\'s question stood', async () => {
  await open();
  const ask = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  vi.spyOn(navigator.mediaDevices, 'getUserMedia').mockImplementation(async (wanted) => {
    await new Promise((answered) => { setTimeout(answered, 6000); });
    return ask(wanted);
  });
  sound.streams[0].track.end();
  await tick(6000);
  sound.streams[1].track.end();
  await tick(6000);
  expect([sound.streams.length, on.lost.mock.calls.length]).toEqual([2, 1]);
});

test('a microphone that another program holds has its own text', async () => {
  sound.deny = 'NotReadableError';
  await expect(openMicrophone(on).ready).rejects.toMatchObject({ msg: 'The microphone of this device could not be opened.' });
});

test('it beeps twice', async () => {
  (await open()).beep();
  expect(sound.beeps).toEqual([0, 0.3]);
});

test('the end stops the track and closes the context, also before the permission is given', async () => {
  (await open()).close();
  expect([sound.streams[0].track.readyState, sound.contexts[0].state]).toEqual(['ended', 'closed']);
  openMicrophone(on).close();
  await tick();
  expect([sound.streams[1].track.readyState, sound.contexts[1].state]).toEqual(['ended', 'closed']);
});

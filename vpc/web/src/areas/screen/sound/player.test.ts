import { afterEach, expect, test, vi } from 'vitest';
import { openPlayer } from './player.ts';

afterEach(() => vi.unstubAllGlobals());

test('a context that the system has put to sleep is woken with the next packet', () => {
  const made: { state: string; resume: () => Promise<void> }[] = [];
  vi.stubGlobal('AudioContext', class { state = 'running'; currentTime = 0; resume = vi.fn(async () => {}); close = async () => {}; constructor() { made.push(this); } });
  vi.stubGlobal('AudioDecoder', class { state = 'configured'; configure() {} decode() {} close() {} });
  vi.stubGlobal('EncodedAudioChunk', class {});
  const player = openPlayer(() => {});
  player.put(new Uint8Array([1]));
  expect(made[0].resume).toHaveBeenCalledTimes(1);                          // the one of his tap
  made[0].state = 'interrupted';                                            // an iPhone after a call
  player.put(new Uint8Array([2]));
  expect(made[0].resume).toHaveBeenCalledTimes(2);
  player.close();
});

/** A browser that notes when each packet starts to sound and where it goes. */
function browser() {
  const seen = { now: 1, made: [] as object[], configured: [] as object[], starts: [] as number[], into: [] as unknown[], stream: {} as MediaStream };
  const destination = { name: 'loudspeaker' };
  const call = { name: 'call', stream: seen.stream };
  vi.stubGlobal('AudioContext', class {
    state = 'running'; destination = destination;
    get currentTime() { return seen.now; }
    constructor(options: object) { seen.made.push(options); }
    resume = async () => {}; close = async () => {};
    createMediaStreamDestination = () => call;
    createBuffer = (_channels: number, frames: number, rate: number) => ({ duration: frames / rate, getChannelData: () => new Float32Array(frames) });
    createBufferSource = () => ({ connect: (to: unknown) => seen.into.push(to), start: (at: number) => seen.starts.push(at), buffer: null });
  });
  vi.stubGlobal('AudioDecoder', class {
    state = 'configured'; output: (sound: object) => void;
    constructor({ output }: { output: (sound: object) => void }) { this.output = output; }
    configure(config: object) { seen.configured.push(config); }
    decode() { this.output({ numberOfChannels: 1, numberOfFrames: 960, sampleRate: 48_000, copyTo() {}, close() {} }); }
    close() {}
  });
  vi.stubGlobal('EncodedAudioChunk', class {});
  return { seen, destination, call };
}

const packet = new Uint8Array([1]);
const AHEAD = { from: 0.1, to: 0.4 };
/** The line stalls until all has sounded; the packet after it says how much is held ahead now. */
function gap(seen: ReturnType<typeof browser>['seen'], put: () => void): number {
  seen.now += 1;
  put();
  return Math.round((seen.starts.at(-1)! - seen.now) * 1000);
}

test('without options it asks the browser for what it always did', () => {
  const { seen, destination } = browser();
  openPlayer(() => {}).put(packet);
  expect(seen.made).toEqual([{ sampleRate: 48_000, latencyHint: 'interactive' }]);
  expect(seen.configured).toEqual([{ codec: 'opus', sampleRate: 48_000, numberOfChannels: 2 }]);
  expect([seen.starts, seen.into]).toEqual([[1.06], [destination]]);
});

test('a voice is one channel', () => {
  const { seen } = browser();
  openPlayer(() => {}, { channels: 1 });
  expect(seen.configured).toEqual([expect.objectContaining({ numberOfChannels: 1 })]);
});

test('it holds 100 ms ahead, 40 more after each gap up to 400, and gives 20 back after 10 s without one', () => {
  const { seen } = browser();
  const player = openPlayer(() => {}, { ahead: AHEAD });
  const put = () => player.put(packet);
  put();
  expect(seen.starts).toEqual([1.1]);
  expect(gap(seen, put)).toBe(140);
  for (let i = 0; i < 500; i += 1) { seen.now = seen.starts.at(-1)!; put(); }        // ten seconds without a gap
  expect(gap(seen, put)).toBe(160);                                                  // 140 - 20, and 40 for this one
  expect([1, 2, 3, 4, 5, 6, 7, 8].map(() => gap(seen, put))).toEqual([200, 240, 280, 320, 360, 400, 400, 400]);
});

test('it leaves a packet out only when 200 ms more wait than it holds ahead', () => {
  const { seen } = browser();
  const player = openPlayer(() => {}, { ahead: AHEAD });
  for (let i = 0; i < 30; i += 1) player.put(packet);                                // nothing sounds meanwhile
  expect(seen.starts.length).toBeGreaterThanOrEqual(10);
  expect(seen.starts.length).toBeLessThanOrEqual(11);
  for (let i = 0; i < 10; i += 1) gap(seen, () => player.put(packet));               // now it holds 400 ms
  seen.starts.length = 0;
  for (let i = 0; i < 9; i += 1) player.put(packet);                                 // up to 580 ms wait
  expect(seen.starts.length).toBe(9);
});

test('given where to go, it plays there, and straight to the loudspeaker when told', () => {
  const { seen, destination, call } = browser();
  let straight = () => {};
  const into = vi.fn((_stream: MediaStream, directly: () => void) => { straight = directly; });
  const player = openPlayer(() => {}, { into });
  expect(into).toHaveBeenCalledWith(seen.stream, expect.any(Function));
  player.put(packet);
  straight();
  player.put(packet);
  expect(seen.into).toEqual([call, destination]);
});

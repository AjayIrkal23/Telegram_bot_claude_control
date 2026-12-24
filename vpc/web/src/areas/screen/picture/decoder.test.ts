import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { readMedia } from '../line/frames.ts';
import { fakeEngines, frame } from '../testing/fakes.ts';
import type { Path } from '../types/wire.ts';
import { codecOf, decodes } from './codecs.ts';
import { Decoder } from './decoder.ts';
import { openEngine, type OpenEngine } from './engine.ts';
import { SAMPLES } from './samples.ts';

let log: string[];
let engines: ReturnType<typeof fakeEngines>;
let decoder: Decoder;
const make = (open: OpenEngine) => new Decoder({
  draw: () => log.push('draw'), ack: (seq, path) => log.push(`ack ${seq} ${path}`), ask: () => log.push('ask'), hopeless: () => log.push('hopeless'),
}, open);
const take = (seq: number, how: Parameters<typeof frame>[1] = {}, path: Path = 'relay') => decoder.take(path, readMedia(frame(seq, how))!);

beforeEach(() => { vi.useFakeTimers(); log = []; engines = fakeEngines(); decoder = make(engines.open); });
afterEach(() => vi.unstubAllGlobals());

const H264 = [0, 0, 0, 1, 0x67, 0x42, 0xc0, 0x28, 0, 0, 1, 0x65, 9];

test('each picture is acknowledged after it was drawn', () => {
  take(1); take(2, { key: false });
  expect(log).toEqual(['draw', 'ack 1 relay', 'draw', 'ack 2 relay']);
});

test('it begins with a whole picture, and asks for one only once a second', () => {
  take(1, { key: false }); take(2, { key: false });
  expect(log).toEqual(['ask']);
  vi.advanceTimersByTime(1100);
  take(3, { key: false });
  expect(log).toEqual(['ask', 'ask']);
  take(4);
  expect(log.slice(2)).toEqual(['draw', 'ack 4 relay']);
});

test('a decoder that breaks or was taken away is made anew, with a whole picture', () => {
  take(1);
  engines.made[0].fail();
  expect(log.at(-1)).toBe('ask');
  expect(engines.made[0].closed).toBe(true);
  take(2, { key: false });
  expect(log.filter((one) => one === 'draw')).toHaveLength(1);
  take(3);
  expect(engines.made).toHaveLength(2);
  expect(log.at(-1)).toBe('ack 3 relay');
  engines.made[0].fail();                                                   // the old one complains late
  expect(engines.made[1].closed).toBe(false);
});

test('after the app was hidden nothing builds on an old picture', () => {
  take(1);
  decoder.again();
  take(2, { key: false });
  expect(log.at(-1)).toBe('ask');
  take(3);
  expect(engines.made).toHaveLength(2);
});

test('when it fails again and again he is told, not the PC', () => {
  decoder = make((_codec, _out, _failed) => ({ put: () => { throw new Error('no'); }, finish: () => {}, close: () => {} }));
  for (let seq = 1; seq <= 5; seq += 1) take(seq);
  expect(log).toEqual(['ask', 'ask', 'ask', 'ask', 'hopeless']);
});

test('the codec is read from the picture, because over the direct path it may come before the message that names it', () => {
  expect(codecOf(new Uint8Array(H264))).toBe('avc1.42C028');
  expect(codecOf(new Uint8Array([0, 0, 1, 0x65, 1, 2, 3, 4]))).toBeNull();
  expect(SAMPLES.map(({ codec, data }) => [codec, codecOf(Uint8Array.from(atob(data), (letter) => letter.charCodeAt(0)))]))
    .toEqual([['avc1.42C028', 'avc1.42C028'], ['avc1.640028', 'avc1.640028'], ['vp8', 'vp8'], ['jpeg', 'jpeg']]);
  take(1, { body: H264 });
  take(2);
  expect(engines.made.map(({ codec }) => codec)).toEqual(['avc1.42C028', 'jpeg']);
  expect(engines.made[0].closed).toBe(true);
});

test('only what really decodes counts: one that throws, one that says nothing, one that fails', async () => {
  const engine = (put: () => void) => ({ put, finish: () => {}, close: () => {} });
  expect(await decodes('x', 'AA==', () => { throw new Error('unknown'); })).toBe(false);
  const silent = decodes('x', 'AA==', () => engine(() => {}));
  vi.advanceTimersByTime(2600);
  expect(await silent).toBe(false);
  expect(await decodes('x', 'AA==', (_, __, failed) => engine(failed))).toBe(false);
  expect(await decodes('x', 'AA==', engines.open)).toBe(true);
});

test('WebCodecs: low delay, no description, every picture closed, and no word after the end', () => {
  const made: any[] = [];
  vi.stubGlobal('VideoDecoder', class {
    state = 'configured'; config: any; chunks: any[] = []; init: any;
    constructor(init: object) { this.init = init; made.push(this); }
    configure(config: object) { this.config = config; }
    decode(chunk: object) { this.chunks.push(chunk); }
    async flush() {}
    close() { this.state = 'closed'; }
  });
  vi.stubGlobal('EncodedVideoChunk', class { constructor(init: object) { Object.assign(this, init); } });
  const out: number[] = [];
  let failed = 0;
  const engine = openEngine('vp8', (seq, picture) => { out.push(seq); picture.close(); }, () => { failed += 1; });
  engine.put(new Uint8Array([1]), true, 3);
  expect(made[0].config).toEqual({ codec: 'vp8', optimizeForLatency: true });
  expect(made[0].chunks[0]).toMatchObject({ type: 'key', timestamp: 3 });
  const close = vi.fn();
  made[0].init.output({ timestamp: 3, displayWidth: 2, displayHeight: 1, close });
  expect(out).toEqual([3]);
  engine.close();
  made[0].init.output({ timestamp: 4, close });
  made[0].init.error(new Error('late'));
  expect([out, failed, close.mock.calls.length]).toEqual([[3], 0, 2]);
});

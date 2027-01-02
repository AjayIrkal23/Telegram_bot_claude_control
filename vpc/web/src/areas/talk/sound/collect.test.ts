import { expect, test } from 'vitest';
import source from './collect.worklet.js?raw';

type Processor = new () => { process(inputs: Float32Array[][]): boolean };

/** Loads the file as a browser does: as a script of its own, which knows two names. */
function load() {
  const packets: Float32Array[] = [];
  let made: [string, Processor] | null = null;
  new Function('AudioWorkletProcessor', 'registerProcessor', source)(
    class { port = { postMessage: (packet: Float32Array) => packets.push(packet) }; },
    (name: string, processor: Processor) => { made = [name, processor]; },
  );
  const [name, Collect] = made!;
  return { name, collect: new Collect(), packets };
}

test('blocks of 128 samples become packets of 960, with nothing lost between them', () => {
  const { name, collect, packets } = load();
  expect(name).toBe('collect');
  for (let block = 0; block < 15; block += 1) {
    expect(collect.process([[Float32Array.from({ length: 128 }, (_, i) => block * 128 + i)]])).toBe(true);
  }
  expect(packets.map((packet) => [packet.length, packet[0], packet.at(-1)])).toEqual([[960, 0, 959], [960, 960, 1919]]);
});

test('a source that is not connected gives no packet', () => {
  const { collect, packets } = load();
  expect(collect.process([[]])).toBe(true);
  expect(packets).toEqual([]);
});

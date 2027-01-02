import { expect, test, vi } from 'vitest';
import vectors from '../../../../../tests/data/talk/wire.json?raw';
import { Newer, NORMAL, pack, Sender, SLOW, unpack } from './wire.ts';

type Vectors = {
  messages: { what: string; message: string; packets: [number, string][] }[];
  weak: { what: string; newest: number[]; heard: object[]; weak: boolean[]; socket: boolean[] }[];
};
const said: Vectors = JSON.parse(vectors);
const bytes = (hex: string) => Uint8Array.from(hex.replace(/ /g, '').match(/../g) ?? [], (pair) => parseInt(pair, 16));
const hex = (all: Uint8Array) => [...all].map((byte) => byte.toString(16).padStart(2, '0')).join('');
const numbers = (messages: Uint8Array<ArrayBuffer>[]) => messages.map((one) => unpack(one.buffer).map(([number]) => number));

test.each(said.messages)('a message: $what', ({ message, packets }) => {
  const read = unpack(bytes(message).buffer);
  expect(read.map(([number, packet]) => [number, hex(packet)])).toEqual(packets.map(([number, packet]) => [number, packet.replace(/ /g, '')]));
  if (packets.length) expect(hex(pack(packets[0][0], read.map(([, packet]) => packet)))).toBe(message.replace(/ /g, ''));
});

/** A sender with both of its lines, and what went over them. */
function lines(accepts = true) {
  const relayed: Uint8Array<ArrayBuffer>[] = [];
  const directed: Uint8Array<ArrayBuffer>[] = [];
  const rate = vi.fn();
  const sender = new Sender((message) => { if (accepts) relayed.push(message); return accepts; }, (message) => { directed.push(message); return true; }, rate);
  let count = 0;
  return {
    sender, relayed, directed, rate,
    put(many = 1) { for (let i = 0; i < many; i += 1) { count += 1; sender.put(new Uint8Array(60)); } },
    hear(lost = 0, via = 'relay', behind = 0) { sender.heard({ seq: count - behind, lost, via }); },
    get count() { return count; },
  };
}

test.each(said.weak)('a sender: $what', (one) => {
  const to = lines();
  to.sender.directOpen = true;
  one.newest.forEach((newest, at) => {
    to.put(newest - to.count);
    to.sender.heard(one.heard[at]);
    expect([to.sender.weak, to.sender.socket], `step ${at}`).toEqual([one.weak[at], one.socket[at]]);
  });
});

test('normally each packet goes at once, and over the direct line with the one before it', () => {
  const to = lines();
  to.put(2);
  expect([numbers(to.relayed), to.directed]).toEqual([[[1], [2]], []]);
  to.sender.directOpen = true;
  to.put(2);
  expect(numbers(to.relayed)).toEqual([[1], [2], [3], [4]]);
  expect(numbers(to.directed)).toEqual([[2, 3], [3, 4]]);
});

test('weak over the direct line: every 40 ms two new ones and the two before, nothing over the socket', () => {
  const to = lines();
  to.sender.directOpen = true;
  to.put(10);
  to.hear(10, 'direct');
  expect(to.rate).toHaveBeenLastCalledWith(SLOW);
  to.relayed.length = 0; to.directed.length = 0;
  to.put(4);
  expect([numbers(to.directed), to.relayed]).toEqual([[[9, 10, 11, 12], [11, 12, 13, 14]], []]);
});

test('weak over the socket: every 60 ms three new ones, and ten good answers end it', () => {
  const to = lines();
  to.put(10);
  to.hear(10);
  to.relayed.length = 0;
  to.put(6);
  expect(numbers(to.relayed)).toEqual([[11, 12, 13], [14, 15, 16]]);
  for (let i = 0; i < 10; i += 1) to.hear(0);
  expect([to.sender.weak, to.rate.mock.calls]).toEqual([false, [[SLOW], [NORMAL]]]);
});

test('what says nothing changes nothing', () => {
  const to = lines();
  to.put(100);
  for (const junk of [{}, { seq: '1', lost: 0, via: 'relay' }, { seq: -1, lost: 50, via: 'relay' }, { seq: 1, lost: NaN, via: 'relay' }, { seq: 1, lost: 50 }, { seq: 1.5, lost: 50, via: 'relay' }]) to.sender.heard(junk);
  expect([to.sender.weak, to.sender.socket, to.rate.mock.calls.length]).toEqual([false, true, 0]);
});

test('what the line refused is not waited for', () => {
  const to = lines(false);
  to.put(200);
  to.hear(0, 'relay', 100);
  expect([to.sender.weak, to.sender.socket]).toEqual([true, true]);
});

test('a receiver takes each number once and only forwards, and counts what never came', () => {
  const newer = new Newer();
  const one = (first: number, many: number) => pack(first, Array.from({ length: many }, () => new Uint8Array([7]))).buffer;
  expect(newer.heard()).toEqual({ seq: 0, lost: 0, via: 'relay' });
  expect(newer.take(one(1, 2), 'direct').map(([number]) => number)).toEqual([1, 2]);
  expect(newer.take(one(1, 2), 'relay')).toEqual([]);
  expect(newer.take(one(2, 2), 'relay').map(([number]) => number)).toEqual([3]);
  expect(newer.heard()).toEqual({ seq: 3, lost: 0, via: 'relay' });
  for (let number = 4; number <= 250; number += 1) newer.take(one(number, 1), 'relay');
  newer.take(one(351, 1), 'relay');
  expect(newer.heard()).toEqual({ seq: 351, lost: 40, via: 'relay' });
});

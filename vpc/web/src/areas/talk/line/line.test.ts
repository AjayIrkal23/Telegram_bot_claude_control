import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { setActive } from '../../../core/state/visible.ts';
import { FakeConnection, FakeSocket } from './fakes.ts';
import { Line, type LineEvents } from './line.ts';
import { pack, unpack } from './wire.ts';

let socket: FakeSocket;
let told: any[];
let heard: number[];
let ends: number[];
let on: LineEvents;
beforeEach(() => {
  vi.useFakeTimers();
  [told, heard, ends, FakeSocket.made, FakeConnection.made] = [[], [], [], [], []];
  socket = new FakeSocket();
  on = { message: (message) => told.push(message), voice: (packet) => heard.push(packet[0]), rate: () => {}, gone: (code) => ends.push(code) };
});
afterEach(() => { setActive(true); vi.unstubAllGlobals(); });

const voice = (first: number, ...packets: number[]) => pack(first, packets.map((byte) => new Uint8Array([byte])));
const state = { t: 'state', phase: 'open', room: 'on', weak: false, since: 5 } as const;

test('every second it says what it took, and each packet of the PC is played once', () => {
  new Line(socket, on);
  socket.open();
  socket.voice(voice(1, 11, 12));
  socket.voice(voice(1, 11, 12));
  vi.advanceTimersByTime(1000);
  expect(heard).toEqual([11, 12]);
  expect(socket.sent.at(-1)).toEqual({ t: 'heard', seq: 2, lost: 0, via: 'relay' });
});

test('voice goes as numbered packets, from the moment the socket is open', () => {
  const line = new Line(socket, on);
  line.put(new Uint8Array([1]));
  expect(socket.packets).toEqual([]);
  socket.open();
  line.put(new Uint8Array([2]));
  expect(socket.packets.map((one) => unpack(one.buffer))).toEqual([[[1, new Uint8Array([2])]]]);
});

test('a socket on which 4,000 bytes wait gets no voice, and messages all the same', () => {
  const line = new Line(socket, on);
  socket.open();
  socket.bufferedAmount = 4001;
  line.put(new Uint8Array([1]));
  expect(socket.packets).toEqual([]);
  expect(line.send({ t: 'here' })).toBe(true);
  expect(socket.said).toEqual([{ t: 'here' }]);
});

test('beside the socket the direct line is offered, carries the voice too and brings it without doubles', async () => {
  vi.stubGlobal('RTCPeerConnection', FakeConnection);
  const line = new Line(socket, on);
  expect(FakeConnection.made).toEqual([]);
  socket.open();
  await vi.advanceTimersByTimeAsync(0);
  const [connection] = FakeConnection.made;
  expect(connection.channels.map(({ label, options }) => [label, options])).toEqual([['voice', { ordered: false, maxRetransmits: 0 }]]);
  expect(socket.said).toEqual([{ t: 'rtc', type: 'offer', sdp: 'offer' }]);
  socket.say({ t: 'rtc', type: 'answer', sdp: 'yes' });
  await vi.advanceTimersByTimeAsync(0);
  expect(connection.remote).toEqual({ type: 'answer', sdp: 'yes' });
  const [channel] = connection.channels;
  channel.open();
  line.put(new Uint8Array([1]));
  expect([channel.sent.length, socket.packets.length]).toEqual([1, 1]);
  channel.onmessage!({ data: voice(1, 21).buffer });
  socket.voice(voice(1, 21, 22));
  expect(heard).toEqual([21, 22]);
  vi.advanceTimersByTime(1000);
  expect(socket.sent.at(-1).via).toBe('relay');
  expect(told).toEqual([]);
});

test('a PC without the direct line says so, and the conversation goes on', async () => {
  vi.stubGlobal('RTCPeerConnection', FakeConnection);
  new Line(socket, on);
  socket.open();
  socket.say({ t: 'error', code: 'no_rtc', msg: '' });
  expect([FakeConnection.made[0].closed, told, ends]).toEqual([true, [], []]);
  socket.say(state);
  expect(told).toEqual([state]);
});

test('8 s without a word of the PC end it, but not while the app is away', () => {
  const line = new Line(socket, on);
  socket.open();
  vi.advanceTimersByTime(7000);
  socket.say(state);
  setActive(false);
  vi.advanceTimersByTime(20_000);
  setActive(true);
  line.wake();
  vi.advanceTimersByTime(7000);
  expect(ends).toEqual([]);
  vi.advanceTimersByTime(1000);
  expect(ends).toEqual([0]);
  expect(socket.readyState).toBe(3);
});

test('the end of the socket is told with its code, once; our own close is not', () => {
  new Line(socket, on);
  socket.open();
  socket.end(4001);
  socket.end(4001);
  expect(ends).toEqual([4001]);
  const other = new FakeSocket();
  const line = new Line(other, on);
  line.close();
  vi.advanceTimersByTime(20_000);
  expect([ends, other.readyState, line.send({ t: 'here' })]).toEqual([[4001], 3, false]);
});

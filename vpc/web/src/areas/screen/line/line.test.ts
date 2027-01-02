import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { Held } from '../input/held.ts';
import { fakeDirects, FakeSocket, frame } from '../testing/fakes.ts';
import type { FromPc, Path, ToPc } from '../types/wire.ts';
import { Joiner, Order, readMedia } from './frames.ts';
import { Line } from './line.ts';

/** The socket and the direct path side by side: input arrives once and in order, and nothing stays held. */
let socket: FakeSocket;
let directs: ReturnType<typeof fakeDirects>;
let line: Line;
let held: Held;
let heard: FromPc[];
let media: [Path, number][];
let direct: boolean[];

beforeEach(() => {
  vi.useFakeTimers();
  [socket, directs, heard, media, direct] = [new FakeSocket(), fakeDirects(), [], [], []];
  line = new Line(socket.as(), {
    message: (message) => heard.push(message), media: (path, buffer) => media.push([path, readMedia(buffer)!.seq]), direct: (on) => direct.push(on),
    cut: () => held.release(), closed: () => {},
  }, directs.open, () => held.any);
  held = new Held((message) => line.send(message));
  socket.open();
});
afterEach(() => { line.close(); held.forget(); });

const wait = (ms: number) => vi.advanceTimersByTime(ms);
/** Both ends say that the direct path is there. */
const goDirect = () => { directs.made.at(-1)!.open(); socket.say({ t: 'path', via: 'direct' }); wait(1000); };
const kinds = (sent: ToPc[]) => sent.map((message) => ('down' in message ? `${message.t} ${message.down}` : message.t));

test('the direct path is offered at once, and everything goes over the socket until it stands', () => {
  expect(directs.made).toHaveLength(1);
  directs.made[0].on.signal({ type: 'offer', sdp: 'v=0' });
  expect(socket.sent).toEqual([{ t: 'rtc', type: 'offer', sdp: 'v=0' }]);
  socket.say({ t: 'rtc', type: 'answer', sdp: 'v=1' });
  expect(directs.made[0].heard).toEqual([{ t: 'rtc', type: 'answer', sdp: 'v=1' }]);
  held.button(0, true);
  expect(kinds(socket.input)).toEqual(['btn true']);
});

test('every message takes one of the two paths', () => {
  goDirect();
  line.send({ t: 'text', s: 'a' });
  line.position(0.1, 0.2, false);
  line.position(0.1, 0.2, true);
  expect(socket.input).toEqual([]);
  expect(directs.made[0].sent).toEqual([{ t: 'text', s: 'a' }, { t: 'mv', x: 0.1, y: 0.2 }]);
  expect(directs.made[0].tossed).toEqual([{ t: 'mv', x: 0.1, y: 0.2 }]);    // without order, but only while nothing is held
  expect(direct.at(-1)).toBe(true);
});

test('input does not change over before the PC has confirmed the path', () => {
  directs.made[0].open();
  wait(5000);
  line.send({ t: 'text', s: 'a' });
  expect(kinds(socket.input)).toEqual(['text']);
  expect(directs.made[0].sent).toEqual([]);
});

test('the PC lets go at every change of path: so do we, and say it, because it may have come after our press', () => {
  held.button(0, true);
  directs.made[0].open();
  socket.say({ t: 'path', via: 'direct' });
  expect(kinds(socket.input)).toEqual(['btn true', 'release']);
  expect(held.any).toBe(false);
});

test('a button pressed over the socket is let go over the socket: the way there takes longer than the new one', () => {
  line.position(0.4, 0.5, false);
  directs.made[0].open();
  socket.say({ t: 'path', via: 'direct' });
  held.button(0, true);
  wait(3000);
  line.position(0.5, 0.5, true);
  held.button(0, false);
  expect(kinds(socket.input)).toEqual(['mv', 'btn true', 'mv', 'btn false']);
  expect(directs.made[0].sent).toEqual([]);
  wait(700);
  line.send({ t: 'text', s: 'still' });                                     // it was silent for too short a time
  expect(kinds(socket.input).at(-1)).toBe('text');
  wait(1100);
  line.send({ t: 'text', s: 'now' });
  expect(directs.made[0].sent).toEqual([{ t: 'text', s: 'now' }]);
});

test('while something is held input never changes over, also when the socket has been silent for long', () => {
  let holds = true;
  const [other, paths] = [new FakeSocket(), fakeDirects()];                 // without `Held`, whose pings keep the socket busy
  const own = new Line(other.as(), { message: () => {}, media: () => {}, direct: () => {}, cut: () => {}, closed: () => {} }, paths.open, () => holds);
  other.open();
  paths.made[0].open();
  other.say({ t: 'path', via: 'direct' });
  wait(5000);
  own.send({ t: 'btn', b: 0, down: false });
  expect(kinds(other.input)).toEqual(['btn false']);
  holds = false;
  wait(1100);
  own.send({ t: 'text', s: 'now' });
  expect(paths.made[0].sent).toEqual([{ t: 'text', s: 'now' }]);
  own.close();
});

test('when the direct path dies in the middle of a drag, the PC is told to let go, over the socket and before anything else', () => {
  goDirect();
  held.button(0, true);
  held.key('ShiftLeft', true);
  directs.made[0].die();
  expect(kinds(socket.input)).toEqual(['release']);
  expect(held.any).toBe(false);
  held.button(0, false);                                                    // the finger goes up later: there is nothing to let go
  held.key('ShiftLeft', false);
  expect(kinds(socket.input)).toEqual(['release']);
  expect(direct.at(-1)).toBe(false);
});

test('a press that meets a dying path does not come after the release', () => {
  goDirect();
  directs.made[0].breaks = true;
  held.button(0, true);
  expect(kinds(socket.input)).toEqual(['release']);
  line.send({ t: 'text', s: 'a' });
  expect(kinds(socket.input)).toEqual(['release', 'text']);
});

test('the PC says that the path is gone before we have noticed', () => {
  goDirect();
  held.key('KeyA', true);
  socket.say({ t: 'path', via: 'relay' });
  expect(kinds(socket.input)).toEqual(['release']);
  expect(directs.made[0].closed).toBe(true);
});

test('after a loss a new offer goes out, which also closes the old path at the PC; after failures it waits longer, and then it stops', () => {
  goDirect();
  directs.made[0].die();
  wait(1900);
  expect(directs.made).toHaveLength(1);
  wait(200);
  expect(directs.made).toHaveLength(2);
  directs.made[1].die();
  wait(9000);
  expect(directs.made).toHaveLength(2);
  wait(1100);
  expect(directs.made).toHaveLength(3);
  directs.made[2].die();
  wait(61_000);
  expect(directs.made).toHaveLength(4);
  directs.made[3].die();
  wait(600_000);
  expect(directs.made).toHaveLength(4);
});

test('a direct path that dies again and again soon after it opened is given up: each time the picture stands still and what he holds is let go', () => {
  for (let i = 0; i < 60; i += 1) {
    const now = directs.made.at(-1)!;
    if (!now.closed) { now.open(); socket.say({ t: 'path', via: 'direct' }); wait(2500); socket.say({ t: 'path', via: 'relay' }); }
    wait(10_000);
  }
  expect(directs.made).toHaveLength(4);
});

test('one that has stood for long is offered again at once, however often it has gone before', () => {
  for (let i = 1; i < 8; i += 1) {
    goDirect(); wait(40_000);
    directs.made.at(-1)!.die(); wait(2100);
    expect(directs.made).toHaveLength(i + 1);
  }
});

test('a paste that is too long for the direct path takes the socket: the path stays, and what comes after it does not overtake it', () => {
  goDirect();
  line.send({ t: 'paste', s: 'ಕ'.repeat(40_000) });
  wait(2000);
  line.send({ t: 'text', s: 'after it' });
  socket.bufferedAmount = 9000;                                             // a slow line still sends it
  wait(5000);
  line.send({ t: 'text', s: 'still' });
  expect([kinds(socket.input), directs.made[0].closed]).toEqual([['paste', 'text', 'text'], false]);
  socket.bufferedAmount = 0;
  wait(1100);
  line.send({ t: 'text', s: 'now' });
  expect(directs.made[0].sent).toEqual([{ t: 'text', s: 'now' }]);
});

test('a PC without a direct path is not asked again', () => {
  socket.say({ t: 'error', code: 'no_rtc', msg: '' });
  wait(100_000);
  expect(directs.made).toHaveLength(1);
  expect(directs.made[0].closed).toBe(true);
  expect(heard).toEqual([]);
});

test('pause and resume also go over the socket: a phone that is put away may freeze before the direct path has sent', () => {
  goDirect();
  line.send({ t: 'pause' });
  line.send({ t: 'resume' });
  expect(kinds(socket.input)).toEqual(['pause', 'resume']);
  expect(kinds(directs.made[0].sent)).toEqual(['pause', 'resume']);
});

test('an acknowledgement takes the path of its picture', () => {
  goDirect();
  line.ack(7, 'direct');
  line.ack(6, 'relay');
  expect(directs.made[0].sent).toEqual([{ t: 'ack', seq: 7 }]);
  expect(socket.sent.at(-1)).toEqual({ t: 'ack', seq: 6 });
});

test('a picture in parts is put together, and a broken one is left out', () => {
  const part = (message: number, at: number, of: number, body: number[]) => {
    const whole = new Uint8Array(8 + body.length);
    const head = new DataView(whole.buffer);
    head.setUint32(0, message, true); head.setUint16(4, at, true); head.setUint16(6, of, true);
    whole.set(body, 8);
    return whole.buffer;
  };
  const whole = [...new Uint8Array(frame(5))];
  const { on } = directs.made[0];
  on.part(part(1, 0, 2, whole.slice(0, 6)));
  on.part(part(1, 1, 2, whole.slice(6)));
  expect(media).toEqual([['direct', 5]]);
  const joiner = new Joiner();
  expect(joiner.add(part(2, 1, 2, [1]))).toBeNull();
  expect(joiner.add(part(3, 0, 2, [1]))).toBeNull();
  expect(joiner.add(part(4, 0, 1, [9]))).toEqual(new Uint8Array([9]).buffer);
  expect(joiner.add(new ArrayBuffer(3))).toBeNull();
});

test('pictures of two paths: a late one is dropped, and a new path begins with a whole picture', () => {
  const order = new Order();
  expect(order.take('relay', { seq: 1, key: false })).toBe('broken');
  expect(order.take('relay', { seq: 1, key: true })).toBe('fine');
  expect(order.take('relay', { seq: 2, key: false })).toBe('fine');
  expect(order.take('direct', { seq: 5, key: false })).toBe('broken');
  expect(order.take('direct', { seq: 6, key: true })).toBe('fine');
  expect(order.take('relay', { seq: 3, key: false })).toBe('late');         // it took the long way and comes after its successor
  expect(order.take('relay', { seq: 4, key: true })).toBe('late');
  expect(order.take('direct', { seq: 7, key: false })).toBe('fine');
});

test('nothing goes into a socket that is not open, and what is no JSON is left out', () => {
  socket.readyState = 2;
  line.send({ t: 'keyframe' });
  line.ack(1, 'relay');
  expect(socket.sent).toEqual([]);
  expect(readMedia(new ArrayBuffer(12))).toBeNull();
});

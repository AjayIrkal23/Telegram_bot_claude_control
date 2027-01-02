import { vi } from 'vitest';
import { readClient } from '../../../core/telegram/telegram.ts';
import type { Direct, DirectEvents } from '../line/direct.ts';
import type { Socket } from '../line/line.ts';
import type { OpenEngine } from '../picture/engine.ts';
import type { FromPc, Monitor, ToPc } from '../types/wire.ts';

/** Stand-ins for what jsdom does not have, for the tests of this area. */
HTMLCanvasElement.prototype.getContext = () => null;

export const DESK: Monitor[] = [
  { id: 'HDMI-2', name: 'TCL', x: 0, y: 0, w: 1920, h: 1080, primary: false },
  { id: 'DP-4', name: 'Samsung', x: 1920, y: 0, w: 1920, h: 1080, primary: true },
  { id: 'HDMI-3', name: 'LG', x: 3840, y: 0, w: 1920, h: 1080, primary: false },
];

/** A picture of the PC as it goes over the line: the head of contracts 14.1 and a body that looks like a JPEG. */
export function frame(seq: number, { key = true, kind = 1, body = [0xff, 0xd8, 1] }: { key?: boolean; kind?: number; body?: number[] } = {}): ArrayBuffer {
  const whole = new Uint8Array(12 + body.length);
  const head = new DataView(whole.buffer);
  head.setUint8(0, kind);
  head.setUint8(1, key ? 1 : 0);
  head.setUint32(4, seq, true);
  whole.set(body, 12);
  return whole.buffer;
}

export class FakeSocket {
  readyState = 0;
  bufferedAmount = 0;
  sent: ToPc[] = [];
  #heard: Record<string, ((event: any) => void)[]> = {};
  addEventListener(name: string, heard: (event: any) => void): void { (this.#heard[name] ??= []).push(heard); }
  #tell(name: string, event: object = {}): void { this.#heard[name]?.forEach((heard) => heard(event)); }
  send(text: string): void { this.sent.push(JSON.parse(text)); }
  close(): void { if (this.readyState < 3) { this.readyState = 3; this.#tell('close'); } }
  open(): void { this.readyState = 1; this.#tell('open'); }
  say(message: FromPc): void { this.#tell('message', { data: JSON.stringify(message) }); }
  picture(seq: number, how?: Parameters<typeof frame>[1]): void { this.#tell('message', { data: frame(seq, how) }); }
  /** What arrived, without what goes by itself. */
  get input(): ToPc[] { return this.sent.filter(({ t }) => t !== 'ack' && t !== 'rtc' && t !== 'ping'); }
  as(): Socket { return this as unknown as Socket; }
}

/** The direct path without WebRTC: the test opens it and lets it die. */
export class FakeDirect implements Direct {
  ready = false;
  waiting = 0;
  sent: ToPc[] = [];
  tossed: ToPc[] = [];
  heard: object[] = [];
  closed = false;
  breaks = false;
  on: DirectEvents;
  constructor(on: DirectEvents) { this.on = on; }
  hear(fields: object): void { this.heard.push(fields); }
  /** A browser also throws at more than 64 KiB. */
  send(text: string): void { if (this.breaks || new TextEncoder().encode(text).length > 65_536) throw new Error('closing'); this.sent.push(JSON.parse(text)); }
  toss(text: string): void { if (this.breaks) throw new Error('closing'); this.tossed.push(JSON.parse(text)); }
  close(): void { this.closed = true; this.ready = false; }
  open(): void { this.ready = true; this.on.opened(); }
  die(): void { this.ready = false; this.on.gone(); }
}

export function fakeDirects() {
  const made: FakeDirect[] = [];
  return { made, open: (on: DirectEvents) => { const one = new FakeDirect(on); made.push(one); return one; } };
}

/** Draws at once. `fail()` breaks the present one, as a browser does that takes its decoder back. */
export function fakeEngines() {
  const made: { codec: string; put: number[]; closed: boolean; fail: () => void }[] = [];
  const open: OpenEngine = (codec, out, failed) => {
    const one = { codec, put: [] as number[], closed: false, fail: failed };
    made.push(one);
    return {
      put: (_data, _key, seq) => { one.put.push(seq); out(seq, { image: document.createElement('canvas'), w: 1280, h: 720, close: () => {} }); },
      finish: () => {}, close: () => { one.closed = true; },
    };
  };
  return { made, open };
}

/** A phone, or a computer again. */
export function be(device: 'phone' | 'computer', agent = 'Mozilla/5.0 (Linux; Android 16; Pixel 9) Chrome/159.0 Mobile Safari/537.36'): void {
  if (device === 'phone') Object.defineProperty(navigator, 'userAgent', { value: agent, configurable: true });
  else delete (navigator as { userAgent?: string }).userAgent;
  readClient();
}

/** Gives an element a place on the page, which jsdom does not work out. */
export function place(element: Element, x: number, y: number, w: number, h: number): void {
  element.getBoundingClientRect = () => ({ x, y, left: x, top: y, right: x + w, bottom: y + h, width: w, height: h, toJSON: () => '' });
}

type Where = { id?: number; buttons?: number; mouse?: boolean; dx?: number; dy?: number };
/** One event of a finger or of a mouse, at the time of the fake clock. */
export function point(element: Element, type: string, x: number, y: number, { id = 1, buttons = type === 'pointerup' ? 0 : 1, mouse = false, dx = 0, dy = 0 }: Where = {}): PointerEvent {
  const event = new PointerEvent(type, {
    bubbles: true, cancelable: true, clientX: x, clientY: y, pointerId: id, pointerType: mouse ? 'mouse' : 'touch', buttons, movementX: dx, movementY: dy,
  });
  Object.defineProperties(event, { timeStamp: { value: performance.now() }, movementX: { value: dx }, movementY: { value: dy } });
  element.dispatchEvent(event);
  return event;
}

/** Fingers of a test: each step says where all of them are. */
export function finger(element: Element, id: number, x: number, y: number) {
  let [atX, atY] = [x, y];
  point(element, 'pointerdown', x, y, { id });
  const self = {
    /** In steps of 4 px, one every 8 ms. */
    by(dx: number, dy: number) {
      const steps = Math.max(1, Math.ceil(Math.max(Math.abs(dx), Math.abs(dy)) / 4));
      for (let i = 0; i < steps; i += 1) {
        vi.advanceTimersByTime(8);
        atX += dx / steps; atY += dy / steps;
        point(element, 'pointermove', atX, atY, { id });
      }
      return self;
    },
    up() { point(element, 'pointerup', atX, atY, { id }); return self; },
    cancel() { point(element, 'pointercancel', atX, atY, { id }); return self; },
  };
  return self;
}

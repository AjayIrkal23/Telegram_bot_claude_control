import type { Heard } from '../types.ts';

/** The voice packets of a conversation (SPEC talk 5.2), as `vpc/talk/wire.py` has them; both are tested against `tests/data/talk/wire.json`. */
const VOICE = 4;                  // the kind in the head of contracts 14.1
const HEAD = 12;
const MOST = 5;                   // packets in one message
const LONGEST = 400;              // bytes of one Opus packet
const RECENT = 250;               // packet numbers in 5 s
export const NORMAL = 24;         // kbit/s
export const SLOW = 16;

type Bytes = Uint8Array<ArrayBuffer>;
type Numbered = [number, Bytes];

export function pack(first: number, packets: Uint8Array[]): Bytes {
  const whole = new Uint8Array(packets.reduce((size, packet) => size + 2 + packet.length, HEAD));
  const view = new DataView(whole.buffer);
  view.setUint8(0, VOICE);
  view.setUint8(1, packets.length);
  view.setUint32(4, first, true);
  let at = HEAD;
  for (const packet of packets) {
    view.setUint16(at, packet.length, true);
    whole.set(packet, at + 2);
    at += 2 + packet.length;
  }
  return whole;
}

/** Empty for a message that does not fit in every way. */
export function unpack(message: ArrayBuffer): Numbered[] {
  if (message.byteLength < HEAD) return [];
  const view = new DataView(message);
  const count = view.getUint8(1);
  const first = view.getUint32(4, true);
  if (view.getUint8(0) !== VOICE || count < 1 || count > MOST || view.getUint16(2, true) || view.getUint32(8, true) || !first) return [];
  const packets: Numbered[] = [];
  let at = HEAD;
  for (let number = first; number < first + count; number += 1) {
    const length = at + 2 <= message.byteLength ? view.getUint16(at, true) : 0;
    at += 2;
    if (length < 1 || length > LONGEST || at + length > message.byteLength) return [];
    packets.push([number, new Uint8Array(message.slice(at, at + length))]);
    at += length;
  }
  return at === message.byteLength ? packets : [];
}

/** The receiver: it takes each number once and only forwards, so doubles go, repeats repair losses and the quicker line wins. */
export class Newer {
  #highest = 0;
  #via: Heard['via'] = 'relay';
  #taken: number[] = [];

  take(message: ArrayBuffer, via: Heard['via']): Numbered[] {
    const fresh = unpack(message).filter(([number]) => number > this.#highest);
    if (fresh.length) {
      this.#highest = fresh.at(-1)![0];
      this.#via = via;
      this.#taken.push(...fresh.map(([number]) => number));
      while (this.#taken[0] <= this.#highest - RECENT) this.#taken.shift();
    }
    return fresh;
  }

  heard(): Heard {
    const of = Math.min(this.#highest, RECENT);
    return { seq: this.#highest, lost: of ? Math.round((100 * (of - this.#taken.length)) / of) : 0, via: this.#via };
  }
}

/** The table of 5.2 and the rule below it. `relay` and `direct` answer false when too much waits on that line. */
export class Sender {
  weak = false;
  /** Set by whoever owns the direct line. */
  directOpen = false;
  #relay: (message: Bytes) => boolean;
  #direct: (message: Bytes) => boolean;
  #rate: (kbit: number) => void;
  #lastFour: Uint8Array[] = [];
  #newest = 0;
  #unsent = 0;
  #good = 0;
  #via = 'relay';
  #behind = 0;
  // the last number that went over the socket, the one that is waited for, and where the waiting ends
  #sent = 0;
  #waited = 0;
  #until = 0;

  constructor(relay: (message: Bytes) => boolean, direct: (message: Bytes) => boolean, rate: (kbit: number) => void) {
    [this.#relay, this.#direct, this.#rate] = [relay, direct, rate];
  }

  get #directOnly(): boolean { return this.weak && this.directOpen && this.#via === 'direct' && this.#behind <= 75; }

  /** May voice go over the socket now. */
  get socket(): boolean { return !this.#directOnly && this.#newest >= this.#until; }

  put(packet: Uint8Array): void {
    this.#newest += 1;
    this.#unsent += 1;
    this.#lastFour = [...this.#lastFour, packet].slice(-4);
    if (this.#directOnly) {
      if (this.#unsent >= 2) { this.#direct(this.#message(4)); this.#unsent = 0; }
    } else if (this.#newest < this.#until) {
      this.#unsent = 0;                                   // words are lost rather than late
    } else if (!this.weak || this.#unsent >= 3) {
      if (!this.weak && this.directOpen) this.#direct(this.#message(2));
      if (this.#relay(this.#message(this.#unsent))) this.#sent = this.#newest;
      this.#unsent = 0;
    }
  }

  /** What the other side says it has; anything else than that changes nothing. */
  heard({ seq, lost, via }: { seq?: unknown; lost?: unknown; via?: unknown }): void {
    if (!Number.isInteger(seq) || (seq as number) < 0 || !Number.isFinite(lost) || (via !== 'direct' && via !== 'relay')) return;
    const behind = this.#newest - (seq as number);
    if (this.weak) {
      this.#good = (lost as number) < 3 && behind < 50 ? this.#good + 1 : 0;
      if (this.#good === 10) { this.weak = false; this.#rate(NORMAL); }
    } else if ((lost as number) >= 10 || behind > 75) {
      this.weak = true;
      this.#good = 0;
      this.#rate(SLOW);
    }
    this.#via = via;
    this.#behind = behind;
    if ((seq as number) >= this.#waited) this.#until = 0;
    // not again for a number that was waited for already: the 5 s are the most
    if (behind > 75 && (seq as number) < this.#sent && this.#sent > this.#waited) {
      this.#waited = this.#sent;
      this.#until = this.#newest + RECENT;
    }
  }

  #message(count: number): Bytes {
    const packets = this.#lastFour.slice(-count);
    return pack(this.#newest - packets.length + 1, packets);
  }
}

import type { Media, Path } from '../types/wire.ts';

export const VIDEO = 1;
export const SOUND = 2;
const HEAD = 12;
const PART_HEAD = 8;
const MOST_PARTS = 4096;        // of 16 KiB: 64 MB, far above any picture

/** The head of contracts 14.1: kind, flags, 0, number, milliseconds. */
export function readMedia(buffer: ArrayBuffer): Media | null {
  if (buffer.byteLength <= HEAD) return null;
  const head = new DataView(buffer);
  return { kind: head.getUint8(0), key: (head.getUint8(1) & 1) === 1, seq: head.getUint32(4, true), data: new Uint8Array(buffer, HEAD) };
}

/** Puts the parts of the channel `video` together again (contracts 14.3). They come in order, or the channel is over. */
export class Joiner {
  #message = -1;
  #parts: Uint8Array[] = [];

  add(buffer: ArrayBuffer): ArrayBuffer | null {
    if (buffer.byteLength < PART_HEAD) return null;
    const head = new DataView(buffer);
    const [message, part, parts] = [head.getUint32(0, true), head.getUint16(4, true), head.getUint16(6, true)];
    if (part === 0) { this.#message = message; this.#parts = []; }
    if (message !== this.#message || part !== this.#parts.length || part >= parts || parts > MOST_PARTS) {
      this.#message = -1;
      return null;
    }
    this.#parts.push(new Uint8Array(buffer, PART_HEAD));
    if (part + 1 < parts) return null;
    const whole = new Uint8Array(this.#parts.reduce((sum, { byteLength }) => sum + byteLength, 0));
    let at = 0;
    for (const piece of this.#parts) { whole.set(piece, at); at += piece.byteLength; }
    this.#message = -1;
    this.#parts = [];
    return whole.buffer;
  }
}

/**
 * Which picture may be shown while two paths are there. The PC numbers its pictures on, whichever way they take, so one that comes
 * late over the old path has a lower number. A picture builds on the one before it: on another path the first has to be a whole one.
 */
export class Order {
  #last = -1;
  #path: Path | null = null;

  /** `late`: drop it. `broken`: drop it and ask for a whole picture. */
  take(path: Path, { seq, key }: Pick<Media, 'seq' | 'key'>): 'fine' | 'late' | 'broken' {
    if (seq <= this.#last) return 'late';
    if (path !== this.#path && !key) return 'broken';
    this.#path = path;
    this.#last = seq;
    return 'fine';
  }
}

import type { Point, Rect } from '../types/view.ts';

const EVERY_MS = 8;
const OURS_MS = 700;                  // so long after a movement of ours the PC's word about the pointer may still be about it

/** How much further the pointer goes than the finger: slowly it can be set on a letter, quickly it crosses the monitor. `speed` in pixels a millisecond. */
export const gain = (speed: number): number => Math.min(3.2, 0.7 + 1.6 * Math.min(speed, 4));

/**
 * The pointer of the PC as this app knows it, 0 to 1 of the monitor. It is always sent as a place and never as a movement, so that a
 * lost message shifts nothing. `show` draws it at once, before anything is sent.
 */
export class Pointer {
  at: Point = { x: 0.5, y: 0.5 };
  #send: (x: number, y: number, sure: boolean) => boolean;
  #show: (at: Point, told: boolean) => void;
  #sent = -Infinity;
  #timer = 0;

  /** `send` answers false when the line is full: then only the newest place goes, a little later. `told`: the PC says it, not he. */
  constructor(send: (x: number, y: number, sure: boolean) => boolean, show: (at: Point, told: boolean) => void) { [this.#send, this.#show] = [send, show]; }

  to({ x, y }: Point): void {
    this.at = { x: Math.min(1, Math.max(0, x)), y: Math.min(1, Math.max(0, y)) };
    this.#show(this.at, false);
    this.#soon();
  }

  /** A movement of a finger on the glass, in CSS pixels; `picture` is the drawn picture. */
  by(dx: number, dy: number, ms: number, picture: Rect): void {
    const much = gain(Math.hypot(dx, dy) / Math.max(1, ms));
    this.to({ x: this.at.x + (dx * much) / picture.w, y: this.at.y + (dy * much) / picture.h });
  }

  /** Before a click: the place first, and surely. */
  settle(): void {
    clearTimeout(this.#timer);
    this.#timer = 0;
    this.#sent = performance.now();
    this.#send(this.at.x, this.at.y, true);
  }

  /** Before a button goes up: a place that still waits goes first. */
  flush(): void { if (this.#timer) this.settle(); }

  /** The PC says that somebody else has moved it. */
  told(at: Point): void {
    if (this.#timer || performance.now() - this.#sent < OURS_MS) return;
    this.at = at;
    this.#show(at, true);
  }

  stop(): void {
    clearTimeout(this.#timer);
    this.#timer = 0;
  }

  #soon(): void {
    if (this.#timer) return;
    const wait = this.#sent + EVERY_MS - performance.now();
    if (wait <= 0 && this.#go()) return;
    this.#timer = window.setTimeout(() => {
      this.#timer = 0;
      if (!this.#go()) this.#soon();
    }, Math.max(wait, 1));
  }

  #go(): boolean {
    const now = performance.now();
    if (!this.#send(this.at.x, this.at.y, false)) { this.#sent = now; return false; }
    this.#sent = now;
    return true;
  }
}

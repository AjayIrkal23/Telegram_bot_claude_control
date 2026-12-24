import type { Quality } from '../types/view.ts';
import type { Rate } from '../types/wire.ts';

/** Contracts 14.2. */
const PHONE: Rate = { maxw: 1280, fps: 30, kbit: 1500 };
const COMPUTER: Rate = { maxw: 1920, fps: 30, kbit: 4000 };
export const SMALL: Rate = { maxw: 640, fps: 10, kbit: 500 };        // each picture of "All"

const LARGEST = 3840;
const ROOM = 1.05;                    // of the display's pixels: a little more does not need another picture
const SETTLED_MS = 200;

/**
 * What the PC should send. `auto`: the size of contracts 14.2, and every pixel of the monitor as soon as he sees the picture larger than
 * that. Only those two sizes: each other one makes the PC start its encoder anew.
 */
export function rateFor(quality: Quality, phone: boolean, monitorWidth: number, shownWidth: number): Rate {
  const usual = phone ? PHONE : COMPUTER;
  const every = Math.min(LARGEST, Math.max(monitorWidth, 320));
  if (quality === 'sharp') return { maxw: every, fps: 15, kbit: phone ? 4000 : 8000 };
  if (quality === 'smooth') return { maxw: Math.min(1280, every), fps: 30, kbit: 1500 };
  if (shownWidth <= usual.maxw * ROOM || every <= usual.maxw) return { ...usual, maxw: Math.min(usual.maxw, every) };
  return { ...usual, maxw: every, kbit: Math.min(12_000, Math.round(usual.kbit * (every / usual.maxw) ** 2 / 100) * 100) };
}

/** Tells the PC what he sees only when it has come to rest: not at every step of a pinch or of the edge. */
export class RateTeller {
  #tell: (rate: Rate) => void;
  #wants: () => Rate;
  #told: Rate;
  #timer = 0;
  #busy = false;

  constructor(wants: () => Rate, tell: (rate: Rate) => void) {
    [this.#wants, this.#tell] = [wants, tell];
    this.#told = wants();
  }

  /** What the stream begins with. */
  first(): Rate {
    clearTimeout(this.#timer);
    return this.#told = this.#wants();
  }

  /** While `busy` nothing is sent; at its end once. */
  busy(on: boolean): void {
    this.#busy = on;
    this.changed();
  }

  changed(): void {
    clearTimeout(this.#timer);
    if (this.#busy) return;
    this.#timer = window.setTimeout(() => {
      const now = this.#wants();
      if (now.maxw === this.#told.maxw && now.fps === this.#told.fps && now.kbit === this.#told.kbit) return;
      this.#told = now;
      this.#tell(now);
    }, SETTLED_MS);
  }

  stop(): void { clearTimeout(this.#timer); }
}

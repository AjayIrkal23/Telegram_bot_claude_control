import type { Quality } from '../types/view.ts';
import type { Rate } from '../types/wire.ts';

/** Contracts 14.2. */
const PHONE: Rate = { maxw: 1280, fps: 30, kbit: 1500 };
const COMPUTER: Rate = { maxw: 1920, fps: 30, kbit: 4000 };
export const SMALL: Rate = { maxw: 640, fps: 10, kbit: 500 };        // each picture of "All"

const SHARP_PHONE = 4000;             // kbit/s: the most that a phone ever asks for
const LARGEST = 3840;
const ROOM = 1.05;                    // of the display's pixels: a little more does not need another picture
const SETTLED_MS = 200;

/**
 * What the PC should send. `auto`: the size of contracts 14.2, and every pixel of the monitor as soon as he sees the picture larger than
 * that. Only those two sizes: each other one makes the PC start its encoder anew. `thrifty` (`network.ts`): never more than 1.5 Mbit/s for a monitor
 * of 1920; half as many pictures keep small text readable then, also 0.1 s after it was scrolled.
 */
export function rateFor(quality: Quality, phone: boolean, monitorWidth: number, shownWidth: number, thrifty = false): Rate {
  const usual = phone || thrifty ? PHONE : COMPUTER;
  const every = Math.min(LARGEST, Math.max(monitorWidth, 320));
  if (quality === 'sharp') return { maxw: every, fps: 15, kbit: phone ? SHARP_PHONE : 8000 };
  if (quality === 'smooth') return { maxw: Math.min(1280, every), fps: 30, kbit: 1500 };
  if (shownWidth <= usual.maxw * ROOM || every <= usual.maxw) return { ...usual, maxw: Math.min(usual.maxw, every) };
  if (thrifty) return { maxw: every, fps: 15, kbit: every > 1920 ? 2000 : 1500 };
  const kbit = Math.round(usual.kbit * (every / usual.maxw) ** 2 / 100) * 100;
  return { ...usual, maxw: every, kbit: Math.min(phone ? SHARP_PHONE : 12_000, kbit) };
}

export const sameRate = (a: Rate, b: Rate): boolean => a.maxw === b.maxw && a.fps === b.fps && a.kbit === b.kbit;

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

  /** What the PC is asked for, also while the word is still on its way to it. */
  get wanted(): Rate { return this.#wants(); }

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
      if (sameRate(now, this.#told)) return;
      this.#told = now;
      this.#tell(now);
    }, SETTLED_MS);
  }

  stop(): void { clearTimeout(this.#timer); }
}

import type { Held } from './held.ts';
import type { Latch } from './latch.ts';
import type { Pointer } from './pointer.ts';

/**
 * Clicks with fingers: the place goes first, then the latched keys, then the button. And the drag lock, which holds the left button until it
 * is tapped again, or the glass is.
 */
export class Clicks {
  #held: Held;
  #latch: Latch;
  #pointer: Pointer;
  #changed: () => void;
  #with: string[] = [];              // the keys that went down for this click
  #freed = false;                    // this tap has ended the lock and is no click
  locked = false;

  constructor(held: Held, latch: Latch, pointer: Pointer, changed: () => void) {
    [this.#held, this.#latch, this.#pointer, this.#changed] = [held, latch, pointer, changed];
  }

  click(button: number): void {
    if (this.locked) return;
    this.#down(button);
    this.#up(button);
  }

  tapDown(): void {
    this.#freed = this.locked;
    if (this.locked) this.lock(false);
    else this.#down(0);
  }

  tapUp(): void {
    if (!this.#freed) this.#up(0);
    this.#freed = false;
  }

  lock(on: boolean): void {
    if (on === this.locked) return;
    this.locked = on;
    if (on) this.#down(0); else this.#up(0);
    this.#changed();
  }

  /** Everything was let go at the PC. */
  clear(): void {
    this.#with = [];
    this.#freed = false;
    if (!this.locked) return;
    this.locked = false;
    this.#changed();
  }

  #down(button: number): void {
    this.#pointer.settle();
    this.#with = this.#latch.take();
    this.#with.forEach((code) => this.#held.key(code, true));
    this.#held.button(button, true);
  }

  #up(button: number): void {
    this.#held.button(button, false);
    this.#with.forEach((code) => this.#held.key(code, false));
    this.#with = [];
  }
}

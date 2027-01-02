import type { Held } from './held.ts';
import type { Latch } from './latch.ts';
import type { Pointer } from './pointer.ts';

/**
 * Clicks with fingers: the place goes first, then the latched keys, then the button. The left button can be held by a tap (for its 250 ms or a
 * drag), by the drag lock, which ends when it or the glass is tapped again, and by a finger on [Left]. It goes up when the last of them lets go.
 */
export class Clicks {
  #held: Held;
  #latch: Latch;
  #pointer: Pointer;
  #changed: () => void;
  #with = new Map<number, string[]>();         // for each button the keys that went down with it
  #fingers = new Map<number, () => void>();    // [Left] and [Right]: a finger is on them
  #tapped = false;
  #cleared = 0;                                // how often everything was let go
  locked = false;

  constructor(held: Held, latch: Latch, pointer: Pointer, changed: () => void) {
    [this.#held, this.#latch, this.#pointer, this.#changed] = [held, latch, pointer, changed];
  }

  /** Something is dragged with [Left], [Right] or the lock: what the other finger does now is moving, not clicking. */
  get drags(): boolean { return this.locked || this.#fingers.size > 0; }

  click(button: number): void {
    if (this.drags) return;
    this.#down(button);
    this.#up(button);
  }

  tapDown(): void {
    if (this.locked) { this.lock(false); return; }                   // that was its use
    if (this.drags) return;
    this.#tapped = true;
    this.#down(0);
  }

  tapUp(): void {
    if (!this.#tapped) return;
    this.#tapped = false;
    this.#up(0);
  }

  lock(on: boolean): void {
    if (on === this.locked) return;
    this.locked = on;
    this.#tapped = false;                                            // the lock takes over from it
    if (on) this.#down(0); else if (!this.#fingers.has(0)) this.#up(0);
    this.#changed();
  }

  /** A finger comes on [Left] or [Right]. `freed`: everything was let go while it was still there. */
  press(button: number, freed: () => void): void {
    if (button === 0 && this.locked) { this.lock(false); return; }
    if (button === 0) this.tapUp();                                  // the click before this one is over
    this.#fingers.set(button, freed);
    this.#down(button);
  }

  lift(button: number): void {
    if (this.#fingers.delete(button) && !(button === 0 && this.locked)) this.#up(button);
  }

  /** Everything was let go at the PC. */
  clear(): void {
    const fingers = [...this.#fingers.values()];
    this.#fingers.clear();
    this.#with.clear();
    this.#cleared += 1;
    this.#tapped = false;
    fingers.forEach((freed) => freed());
    if (!this.locked) return;
    this.locked = false;
    this.#changed();
  }

  #down(button: number): void {
    if (this.#held.pressed(button)) return;
    const cleared = this.#cleared;
    this.#pointer.settle();
    if (cleared !== this.#cleared) return;                           // the direct path broke in that send: nothing may go down after it
    const keys = this.#latch.take();
    this.#with.set(button, keys);
    keys.forEach((code) => this.#held.key(code, true));
    this.#held.button(button, true);
  }

  #up(button: number): void {
    if (this.#held.pressed(button)) this.#pointer.flush();           // or what he drags is dropped a little before the place
    this.#held.button(button, false);
    this.#with.get(button)?.forEach((code) => this.#held.key(code, false));
    this.#with.delete(button);
  }
}

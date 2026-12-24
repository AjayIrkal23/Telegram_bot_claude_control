/** The keys that go with another one, on the key row of a phone. */
export const LATCHES = ['ControlLeft', 'AltLeft', 'MetaLeft', 'ShiftLeft'] as const;
export type LatchKey = (typeof LATCHES)[number];
export type LatchState = 'once' | 'locked';

/**
 * One tap: for the next key or click. A second one: held down on the PC until the third, so that Alt and Tab, Tab, Tab goes through the
 * windows. `hold` presses and lets go there.
 */
export class Latch {
  #state = new Map<LatchKey, LatchState>();
  #hold: (code: LatchKey, down: boolean) => void;
  #changed: () => void;

  constructor(hold: (code: LatchKey, down: boolean) => void, changed: () => void) { [this.#hold, this.#changed] = [hold, changed]; }

  get any(): boolean { return this.#state.size > 0; }
  of(code: LatchKey): LatchState | undefined { return this.#state.get(code); }

  tap(code: LatchKey): void {
    const now = this.#state.get(code);
    if (!now) this.#state.set(code, 'once');
    else if (now === 'once') { this.#state.set(code, 'locked'); this.#hold(code, true); }
    else { this.#state.delete(code); this.#hold(code, false); }
    this.#changed();
  }

  /** Those for the next key only; with that they are used up. The locked ones are down at the PC already. */
  take(): LatchKey[] {
    const once = LATCHES.filter((code) => this.#state.get(code) === 'once');
    once.forEach((code) => this.#state.delete(code));
    if (once.length) this.#changed();
    return once;
  }

  /** Everything was let go at the PC. */
  clear(): void {
    if (!this.#state.size) return;
    this.#state.clear();
    this.#changed();
  }
}

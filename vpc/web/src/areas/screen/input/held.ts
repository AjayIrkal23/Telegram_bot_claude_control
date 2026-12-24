import type { ToPc } from '../types/wire.ts';

const PING_MS = 500;                  // the PC lets go of everything after 2 s of silence

/**
 * What is held down on the PC because of us: keys and mouse buttons. The one place that sends `key` and `btn`, so that nothing goes down that is
 * not known here, and nothing is let go that was never pressed.
 */
export class Held {
  #send: (message: ToPc) => void;
  #keys = new Set<string>();
  #buttons = new Set<number>();
  #timer = 0;

  constructor(send: (message: ToPc) => void) { this.#send = send; }

  get any(): boolean { return this.#keys.size > 0 || this.#buttons.size > 0; }
  has(code: string): boolean { return this.#keys.has(code); }
  pressed(button: number): boolean { return this.#buttons.has(button); }
  get keys(): string[] { return [...this.#keys]; }

  /** A key that is down already is said again: that is how a held letter repeats on a PC that does not do it by itself. */
  key(code: string, down: boolean): void {
    if (!down && !this.#keys.has(code)) return;
    if (down) this.#keys.add(code); else this.#keys.delete(code);
    this.#watch();
    this.#send({ t: 'key', code, down });
  }

  button(b: number, down: boolean): void {
    if (down === this.#buttons.has(b)) return;
    if (down) this.#buttons.add(b); else this.#buttons.delete(b);
    this.#watch();
    this.#send({ t: 'btn', b, down });
  }

  /** Everything goes up, also what the PC may hold without our knowledge. */
  release(): void {
    this.forget();
    this.#send({ t: 'release' });
  }

  /** The line is gone, and with it what it held: the PC lets go by itself. */
  forget(): void {
    this.#keys.clear();
    this.#buttons.clear();
    this.#watch();
  }

  #watch(): void {
    if (!this.any) {
      clearInterval(this.#timer);
      this.#timer = 0;
    } else if (!this.#timer) this.#timer = window.setInterval(() => this.#send({ t: 'ping' }), PING_MS);
  }
}

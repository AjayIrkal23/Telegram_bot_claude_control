import type { Held } from './held.ts';
import { isModifier } from './codes.ts';

export type KeyLike = Pick<KeyboardEvent, 'code' | 'key' | 'keyCode' | 'isComposing' | 'ctrlKey' | 'metaKey' | 'shiftKey' | 'altKey' | 'timeStamp' | 'preventDefault'>;

const AT_ONCE_MS = 20;

/** A computer's keyboard while the picture has it (ui-screen.md 3). `cmdIsCtrl`: on a Mac, ⌘C is meant as Ctrl+C. `leave`: Ctrl+Alt+Shift, back to the page. */
export class Keys {
  #held: Held;
  #cmdIsCtrl: () => boolean;
  #leave: () => void;
  #ctrlAt = -Infinity;

  constructor(held: Held, cmdIsCtrl: () => boolean, leave: () => void) { [this.#held, this.#cmdIsCtrl, this.#leave] = [held, cmdIsCtrl, leave]; }

  #meant(code: string): string { return this.#cmdIsCtrl() ? code.replace(/^(Meta|OS)/, 'Control') : code; }

  down(event: KeyLike): void {
    // Letters that are put together from several keys (Hindi, Chinese, accents) come as text.
    if (event.isComposing || event.keyCode === 229 || event.key === 'Dead' || !event.code || event.code === 'Unidentified') return;
    // The browser's own paste event carries the text of this computer; without it there is none to send.
    const pastes = event.code === 'KeyV' && event.ctrlKey !== event.metaKey && !event.shiftKey && !event.altKey;
    if (pastes) return;
    event.preventDefault();
    const code = this.#meant(event.code);
    // Windows says AltGr as Ctrl and Alt at once: that Ctrl was never pressed.
    if (event.code === 'ControlLeft') this.#ctrlAt = event.timeStamp;
    if (event.key === 'AltGraph' && event.timeStamp - this.#ctrlAt < AT_ONCE_MS) this.#held.key('ControlLeft', false);
    this.#held.key(code, true);
    if (this.#three(event)) { this.#held.release(); this.#leave(); }
  }

  up(event: KeyLike): void {
    if (event.code) event.preventDefault();
    const code = this.#meant(event.code);
    // A Mac says nothing of keys that are let go while ⌘ is down: they go up with it.
    if (/^(Meta|OS)/.test(event.code)) this.#held.keys.filter((one) => !isModifier(one)).forEach((one) => this.#held.key(one, false));
    this.#held.key(code, false);
  }

  #three({ ctrlKey, altKey, shiftKey, code }: KeyLike): boolean { return isModifier(code) && ctrlKey && altKey && shiftKey; }
}

import type { Held } from './held.ts';
import { isModifier } from './codes.ts';

export type KeyLike = Pick<KeyboardEvent, 'code' | 'key' | 'keyCode' | 'isComposing' | 'ctrlKey' | 'metaKey' | 'shiftKey' | 'altKey' | 'timeStamp' | 'preventDefault'>;

const AT_ONCE_MS = 20;

/** A Mac, an iPad or an iPhone: their keyboards write ⌘ where others write Ctrl. */
export const onApple = (): boolean => /Mac|iPhone|iPad/.test(navigator.userAgent);

/** The browser's own paste, whose event brings the text of this device: ⌘V on Apple's keyboards, Ctrl+V on all others. The other one is a key like any. */
export const pastes = ({ code, ctrlKey, metaKey, shiftKey, altKey }: Pick<KeyboardEvent, 'code' | 'ctrlKey' | 'metaKey' | 'shiftKey' | 'altKey'>): boolean =>
  code === 'KeyV' && !shiftKey && !altKey && (onApple() ? metaKey && !ctrlKey : ctrlKey && !metaKey);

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
    if (pastes(event)) return;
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

  /** AltGr of Windows with Shift, which writes letters, also says all three: only a Ctrl that he holds himself counts. */
  #three({ ctrlKey, altKey, shiftKey, code }: KeyLike): boolean {
    return isModifier(code) && ctrlKey && altKey && shiftKey && (this.#held.has('ControlLeft') || this.#held.has('ControlRight'));
  }
}

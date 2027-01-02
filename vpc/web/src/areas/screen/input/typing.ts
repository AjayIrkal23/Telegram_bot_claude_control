import { pastes } from './keys.ts';

/**
 * The keyboard of a phone. It names no keys: it changes the text of a field, puts words together, corrects them, writes with a swipe. So the field is
 * compared with what it held before, and the difference goes to the PC: Backspace for what is gone, then the new letters. That is right for every
 * keyboard, and a letter goes out at once, not when its word is finished.
 */
export type TypingEvents = {
  /** One or more characters. */
  text(text: string): void;
  key(code: string): void;
  /** Several lines at once were pasted by the keyboard. */
  paste(text: string): void;
};

/** One space stays in the field, or Backspace would have nothing to do and say nothing. */
export const REST = ' ';

const letters = (text: string): number =>
  (typeof Intl.Segmenter === 'function' ? [...new Intl.Segmenter().segment(text)] : [...text]).length;

export function difference(before: string, after: string): { gone: number; text: string } {
  let same = 0;
  while (same < before.length && same < after.length && before[same] === after[same]) same += 1;
  // Never through the middle of an emoji.
  if (same && /[\uD800-\uDBFF]/.test(before[same - 1] ?? '')) same -= 1;
  return { gone: letters(before.slice(same)), text: after.slice(same) };
}

/** Keys of a real keyboard at a phone or tablet, which name themselves. The field gives what Backspace and Enter do, without a held key. */
const NAMED = new Set(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Tab', 'Escape', 'Home', 'End', 'PageUp', 'PageDown', 'Delete', 'Insert']);
const FIELDS = new Set(['Backspace', 'Enter']);

export class Typing {
  #field: HTMLTextAreaElement;
  #on: TypingEvents;
  #before = REST;
  #composing = false;

  constructor(field: HTMLTextAreaElement, on: TypingEvents) {
    [this.#field, this.#on] = [field, on];
    this.reset();
  }

  reset(): void {
    this.#composing = false;
    this.#rest();
  }

  #rest(): void {
    this.#before = REST;
    if (this.#field.value !== REST) this.#field.value = REST;
    this.#field.setSelectionRange(REST.length, REST.length);
  }

  start(): void { this.#composing = true; }

  /** After `input`, and after a word was put together. */
  read(says = false): void {
    const composing = says || this.#composing;                       // not every web view marks its `input` events
    const { value } = this.#field;
    const { gone, text } = difference(this.#before, value);
    this.#before = value;
    for (let i = 0; i < gone; i += 1) this.#on.key('Backspace');
    if (text.length > 1 && /[\r\n]/.test(text.trimEnd())) this.#on.paste(text);
    else if (text) this.#split(text);
    // While a word is put together the field belongs to the keyboard: writing into it would make it lose or double letters.
    if (!value || !composing) this.#rest();
  }

  /** `insertCompositionText` can come once more after this, so the field is only tidied when the keyboard has finished with it. */
  end(): void {
    this.#composing = false;
    this.read(true);
    window.setTimeout(() => { if (!this.#composing) this.read(); }, 0);
  }

  /** The code of a key that names itself, or null for what the field will say. */
  static named(event: Pick<KeyboardEvent, 'key' | 'code' | 'keyCode' | 'ctrlKey' | 'altKey' | 'metaKey' | 'shiftKey'>): string | null {
    const { key, code, keyCode, ctrlKey, altKey, metaKey, shiftKey } = event;
    if (keyCode === 229 || pastes(event)) return null;
    if (NAMED.has(key) || /^F\d+$/.test(key) || (FIELDS.has(key) && (ctrlKey || altKey || metaKey || shiftKey))) return key;
    return (ctrlKey || altKey || metaKey) && code && code !== 'Unidentified' && key.length === 1 ? code : null;
  }

  #split(text: string): void {
    for (const part of text.split(/(\n)/)) {
      if (part === '\n') this.#on.key('Enter');
      else if (part) this.#on.text(part);
    }
  }
}

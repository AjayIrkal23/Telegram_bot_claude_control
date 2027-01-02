import { useEffect, useRef, type KeyboardEvent, type Ref } from 'react';
import type { Stage } from '../stage.ts';
import css from './input.module.css';
import { clean, difference, special } from './typing.ts';

/** One character stays in the field, else Backspace would have nothing to take away and say nothing. */
const REST = ' ';
const NAMES: Record<string, string> = {
  Escape: 'Esc', ArrowUp: 'Up', ArrowDown: 'Down', ArrowLeft: 'Left', ArrowRight: 'Right', PageUp: 'PgUp', PageDown: 'PgDn', Home: 'Home', End: 'End', Insert: 'Insert',
};
const FUNCTION_KEY = /^F([1-9]|1[0-2])$/;

/**
 * The keyboard of a phone, key by key: for vim, a password, Tab. Such a keyboard names no keys; it changes the text of a field, corrects it, writes with a
 * swipe. So after every input the field is compared with what stood in it, and the difference goes to the PC (as noVNC does).
 */
export function KeysField({ stage, name, onPaste, onFocus, onBlur, ref }: {
  stage: Stage | null; name: string; onPaste: (text: string) => void; onFocus: () => void; onBlur: () => void; ref: Ref<HTMLTextAreaElement>;
}) {
  const own = useRef<HTMLTextAreaElement | null>(null);
  const before = useRef(REST);
  const composing = useRef(false);
  const rest = () => {
    const field = own.current;
    if (!field) return;
    before.current = REST;
    if (field.value !== REST) field.value = REST;
    field.setSelectionRange(REST.length, REST.length);
  };
  const read = () => {
    const value = clean(own.current!.value);
    const keys = difference(before.current, value);
    // Many a keyboard has a clipboard of its own and says no `paste` for it, only the text. Several lines are shown first all the same, or a shell runs each.
    if (/^[^\x7f]*\r./s.test(keys)) { rest(); onPaste(keys); return; }
    stage?.type(keys);
    before.current = value;
    // While a word is put together the field belongs to the keyboard: writing into it makes it lose or double letters.
    if (!value || !composing.current) rest();
  };
  useEffect(rest, []);

  const press = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.nativeEvent.isComposing || event.keyCode === 229) return;
    const key = NAMES[event.key] ?? (FUNCTION_KEY.test(event.key) ? event.key : event.key === 'Tab' ? (event.shiftKey ? 'BackTab' : 'Tab') : event.key === 'Enter' && event.shiftKey ? 'NewLine' : '');
    if (key) {
      event.preventDefault();
      const held = stage?.takeHeld() ?? { ctrl: false, alt: false };
      stage?.put(special(key, { ctrl: held.ctrl || event.ctrlKey, alt: held.alt || event.altKey }, stage.arrows));
    } else if ((event.ctrlKey || event.altKey) && !event.metaKey && event.key.length === 1) {           // a real keyboard at a tablet
      if (event.ctrlKey && event.key.toLowerCase() === 'v') return;                                     // it pastes
      event.preventDefault();
      if (event.ctrlKey && !stage?.get().ctrl) stage?.latch('ctrl');
      if (event.altKey && !stage?.get().alt) stage?.latch('alt');
      stage?.type(event.key);
    }
  };
  return (
    <textarea ref={(element) => { own.current = element; if (typeof ref === 'function') ref(element); else if (ref) ref.current = element; }}
      className={css.keys} aria-label={name} rows={1} autoCapitalize="off" autoComplete="off" autoCorrect="off" spellCheck={false}
      onInput={read} onKeyDown={press} onFocus={() => { rest(); onFocus(); }} onBlur={onBlur}
      onCompositionStart={() => { composing.current = true; }}
      onCompositionEnd={() => {
        composing.current = false;
        // Some keyboards say one more `input` after this; the field is tidied when they have finished with it.
        window.setTimeout(() => { if (!composing.current && own.current) read(); }, 0);
      }}
      onPaste={(event) => { event.preventDefault(); onPaste(event.clipboardData.getData('text/plain')); }} />
  );
}

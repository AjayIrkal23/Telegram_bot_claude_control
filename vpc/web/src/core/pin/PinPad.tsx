import { IconArrowBigUp, IconArrowBigUpFilled, IconBackspace } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import type { Bytes } from '../lib/bytes.ts';
import { PinBuffer } from '../lib/pin.ts';
import { onVisible } from '../state/visible.ts';
import { haptic } from '../telegram/haptic.ts';
import { Button } from '../kit/Button.tsx';
import css from './pin.module.css';

const DIGITS = ['1', '2', '3', '4', '5', '6', '7', '8', '9'];
const LETTERS = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm'];
// A PIN may hold any character: together with the letters and the space key this is every one of ASCII.
const SIGNS = ['1234567890', '-_/:;()€&@$', '.,?!\'"#%+=*', '<>[]{}\\|^~`'];

/** The pads that are open, the newest last: of two sheets over each other only the top one takes what the keyboard types. */
const pads: object[] = [];

export type PinPadProps = {
  /** Gets the bytes and has to hand them to a seal, which wipes them. */
  onSubmit: (pin: Bytes, buffer: PinBuffer) => void;
  submit: string; busy?: boolean; disabled?: boolean;
  /** Changes when the PIN was wrong: the dots shake. */
  wrong?: number;
  /** A new PIN is compared with this one and stays in the buffer; `onSubmit` then gets no bytes until both are the same. */
  check?: (buffer: PinBuffer) => boolean;
};

/**
 * An own keypad: the phone's keyboard never sees the PIN and the browser never offers to save it. What is typed goes into a
 * `PinBuffer` at once; the page only knows how many characters there are. It is emptied when the app is hidden.
 */
export function PinPad({ onSubmit, submit, busy, disabled, wrong = 0, check }: PinPadProps) {
  const buffer = useRef<PinBuffer>(null as unknown as PinBuffer);
  buffer.current ??= new PinBuffer();
  const pad = useRef<HTMLDivElement>(null);
  const [length, setLength] = useState(0);
  const [mode, setMode] = useState<'digits' | 'letters' | 'signs'>('digits');
  const [upper, setUpper] = useState(false);
  const off = busy || disabled;

  const press = (char: string) => {
    if (off || !buffer.current.push(char)) return;
    haptic('light');
    setLength(buffer.current.length);
    if (upper) setUpper(false);
  };
  const erase = () => { buffer.current.pop(); setLength(buffer.current.length); };
  const send = () => {
    if (off || !buffer.current.length || pad.current?.closest('[data-closing]')) return;       // his Enter after he closed the sheet sends nothing
    if (check && !check(buffer.current)) { setLength(buffer.current.length); return; }
    onSubmit(buffer.current.take(), buffer.current);
    setLength(0);
  };
  const latest = useRef({ press, erase, send });
  latest.current = { press, erase, send };

  useEffect(() => {
    const me = buffer.current;
    pads.push(me);
    const typed = (event: KeyboardEvent) => {
      const shortcut = (event.ctrlKey || event.altKey) && !event.getModifierState('AltGraph');       // Windows says Ctrl and Alt for AltGr, which types signs
      if (pads.at(-1) !== me || shortcut || event.metaKey || event.isComposing || event.target instanceof HTMLInputElement) return;
      const onButton = event.target instanceof HTMLButtonElement;
      if (event.key === 'Backspace') latest.current.erase();
      else if (event.key === 'Enter' && !onButton) latest.current.send();
      else if (event.key.length === 1 && !(event.key === ' ' && onButton)) latest.current.press(event.key);
      else return;
      event.preventDefault();
    };
    const empty = () => { buffer.current.clear(); setLength(0); };
    window.addEventListener('keydown', typed);
    const unseen = onVisible((visible) => { if (!visible) empty(); });
    return () => { window.removeEventListener('keydown', typed); unseen(); pads.splice(pads.indexOf(me), 1); me.clear(); };
  }, []);

  const key = (char: string) => (
    <button key={char} type="button" disabled={off} onClick={() => press(char)}>{char}</button>
  );
  const rows = mode === 'letters' ? LETTERS.map((row) => (upper ? row.toUpperCase() : row)) : SIGNS;
  return (
    // A click takes no focus: the Enter that follows is for the PIN, not for the key that was clicked last.
    <div ref={pad} className={css.pad} onMouseDown={(event) => event.preventDefault()}>
      <div key={wrong} className={css.dots} data-wrong={wrong || undefined} role="status" aria-label={`${length} characters typed`}>
        {Array.from({ length }, (_, i) => <i key={i} />)}
      </div>
      {mode === 'digits' ? (
        <div className={css.digits}>
          {DIGITS.map(key)}
          <button type="button" className={css.quiet} onClick={() => setMode('letters')}>abc</button>
          {key('0')}
          <button type="button" className={css.quiet} aria-label="Delete the last character" disabled={off || !length} onClick={erase}>
            <IconBackspace size={20} stroke={1.6} aria-hidden="true" />
          </button>
        </div>
      ) : (
        <div className={css.letters} data-letters>
          {rows.map((row, i) => (
            <div key={i}>
              {i === 2 && mode === 'letters' && (
                <button type="button" className={css.quiet} aria-label="Capital letter" aria-pressed={upper} onClick={() => setUpper(!upper)}>
                  {upper ? <IconArrowBigUpFilled size={20} aria-hidden="true" /> : <IconArrowBigUp size={20} stroke={1.7} aria-hidden="true" />}
                </button>
              )}
              {[...row].map(key)}
              {i === 2 && (
                <button type="button" className={css.quiet} aria-label="Delete the last character" disabled={off || !length} onClick={erase}>
                  <IconBackspace size={20} stroke={1.7} aria-hidden="true" />
                </button>
              )}
            </div>
          ))}
          <div className={css.modes}>
            <button type="button" className={css.quiet} onClick={() => setMode('digits')}>123</button>
            <button type="button" className={css.space} aria-label="Space" disabled={off} onClick={() => press(' ')}>space</button>
            <button type="button" className={css.quiet} onClick={() => setMode(mode === 'letters' ? 'signs' : 'letters')}>
              {mode === 'letters' ? '#+=' : 'abc'}
            </button>
          </div>
        </div>
      )}
      <Button kind="primary" wide busy={busy} disabled={disabled || !length} onClick={send}>{submit}</Button>
    </div>
  );
}

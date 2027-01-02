import { useEffect, useRef, useState, type PointerEvent, type ReactNode } from 'react';
import { haptic } from '../telegram/haptic.ts';
import { isPhone } from '../telegram/telegram.ts';
import type { IconType } from '../types/area.ts';
import css from './button.module.css';
import { useBusy } from './useBusy.ts';

export type ButtonProps = {
  children?: ReactNode; onClick?: () => unknown; kind?: 'primary' | 'soft' | 'plain' | 'danger';
  /** Drawn only where no word stands beside it. */
  icon?: IconType;
  /** For a button that shows only its icon. */
  label?: string;
  busy?: boolean; disabled?: boolean; wide?: boolean; autoFocus?: boolean; pressed?: boolean; submit?: boolean; className?: string;
  /** It leads to the page that is open. */
  current?: boolean;
  /** The id of the form that it sends from outside, as in `actions` of a sheet. */
  form?: string;
};

/** `onClick` may answer with a promise: the button then works until it ends. */
export function Button({ children, onClick, kind = 'soft', icon: Icon, label, busy, disabled, wide, autoFocus, pressed, current, submit, form, className = '' }: ButtonProps) {
  const [working, run] = useBusy();
  const on = busy || working;
  return (
    <button type={submit ? 'submit' : 'button'} form={form} className={`${css.button} ${className}`} data-kind={kind} data-wide={wide || undefined}
      data-icon={!children || undefined} data-autofocus={autoFocus || undefined} aria-label={label} title={children ? undefined : label}
      aria-pressed={pressed} aria-current={current ? 'page' : undefined} aria-busy={on || undefined} disabled={disabled} onClick={() => { if (!on) void run(() => onClick?.()); }}>
      {on ? <span className={css.ring} aria-hidden="true" /> : Icon && !children && <Icon size={20} stroke={1.6} aria-hidden="true" />}
      {children && <span className={css.text}>{children}</span>}
    </button>
  );
}

export const HOLD_MS = 1200;

export type HoldButtonProps = {
  children: ReactNode; onHold: () => unknown; disabled?: boolean;
  /** What a keyboard types in place of holding: the name of the PC. */
  word?: string;
};

/** For what cannot be undone: held for 1.2 s, or, with a keyboard, the word typed and Enter. */
export function HoldButton({ children, onHold, disabled, word }: HoldButtonProps) {
  const [held, setHeld] = useState(false);
  const [typed, setTyped] = useState('');
  const [busy, run] = useBusy();
  const timer = useRef(0);
  const stop = () => { clearTimeout(timer.current); setHeld(false); };
  useEffect(() => () => clearTimeout(timer.current), []);
  const done = () => { stop(); haptic('heavy'); void run(onHold); };
  const start = (event: PointerEvent) => {
    if (disabled || busy || event.button > 0) return;
    clearTimeout(timer.current);                 // a second finger begins anew; the clock of the first would run on for ever
    haptic('light');
    setHeld(true);
    timer.current = window.setTimeout(done, HOLD_MS);
  };
  return (
    <div className={css.holdBox}>
      <button type="button" className={css.hold} data-held={held || undefined} disabled={disabled} aria-busy={busy || undefined}
        onPointerDown={start} onPointerUp={stop} onPointerLeave={stop} onPointerCancel={stop} onContextMenu={(event) => event.preventDefault()}>
        <span className={css.holdFill} aria-hidden="true" />
        <span className={css.holdText}>{children}</span>
      </button>
      {word && !isPhone && (
        <form className={css.typeBox} onSubmit={(event) => { event.preventDefault(); if (!disabled && !busy && typed.trim().toLowerCase() === word.toLowerCase()) done(); }}>
          <label>
            <span>or type <b>{word}</b> and press Enter</span>
            <input value={typed} onChange={(event) => setTyped(event.target.value)} autoComplete="off" autoCapitalize="off" spellCheck={false} />
          </label>
        </form>
      )}
    </div>
  );
}

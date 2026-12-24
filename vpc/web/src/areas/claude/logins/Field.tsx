import { useId, type ReactNode } from 'react';
import css from '../claude.module.css';
import own from './login.module.css';

type Props = {
  label: string; value: string; onChange: (value: string) => void; onSend: () => void; type?: 'text' | 'email'; mono?: boolean;
  /** What is wrong with it, in one sentence. */
  wrong?: string; maxLength?: number;
  /** The buttons that belong to it: they stay above the phone's keyboard with it. */
  children: ReactNode;
};

/** One field that is sent with Enter. The browser neither keeps nor changes what is typed. */
export function Field({ label, value, onChange, onSend, type = 'text', mono, wrong, maxLength, children }: Props) {
  const id = useId();
  return (
    <form className={own.field} onSubmit={(event) => { event.preventDefault(); onSend(); }} noValidate>
      <label htmlFor={id}>{label}</label>
      <input id={id} type={type} value={value} maxLength={maxLength} data-mono={mono || undefined} autoComplete="off" autoCapitalize="off" autoCorrect="off"
        spellCheck={false} aria-invalid={wrong ? true : undefined} aria-describedby={wrong ? `${id}w` : undefined} onChange={(event) => onChange(event.target.value)} />
      {wrong && <p id={`${id}w`} className={own.wrong} role="alert">{wrong}</p>}
      <div className={css.buttons}>{children}</div>
    </form>
  );
}

import { useId, type ReactNode } from 'react';
import { haptic } from '../telegram/haptic.ts';
import type { IconType } from '../types/area.ts';
import css from './rows.module.css';
import { useBusy } from './useBusy.ts';

/** Rows that belong together. `title` stands above them, `note` one line below. */
export function Section({ title, note, action, children }: { title?: string; note?: ReactNode; action?: ReactNode; children?: ReactNode }) {
  const id = useId();
  return (
    <section className={css.section} aria-labelledby={title ? id : undefined}>
      {(title || action) && <div className={css.heading}>{title && <h2 id={id}>{title}</h2>}{action}</div>}
      <div data-card>{children}</div>
      {note && <p className={css.note}>{note}</p>}
    </section>
  );
}

export type RowProps = {
  title: ReactNode; note?: ReactNode; value?: ReactNode;
  /** Not drawn: a row says in words what it is. */
  icon?: IconType;
  /** What stands at the left of the words: a sign, or whether it is a folder or a file. */
  lead?: ReactNode;
  /** A control of its own at the right end: a switch, a button. */
  end?: ReactNode;
  /** The whole row is the button. */
  onClick?: () => unknown;
  /** Why it cannot be used here. The row stays, greyed: with a short reason as its value, with a longer one below. */
  absent?: string | null;
  danger?: boolean; selected?: boolean; mono?: boolean;
};

const SHORT = 26;

export function Row({ title, note, value, lead, end, onClick, absent, danger, selected, mono }: RowProps) {
  const [busy, run] = useBusy();
  const brief = absent && absent.length <= SHORT ? absent : null;
  const below = absent ? (brief ? null : absent) : note;
  const right = brief ?? value;
  const body = (
    <>
      {lead}
      <span className={css.texts}>
        <span className={css.title} data-mono={mono || undefined}>{title}</span>
        {below && <span className={css.sub}>{below}</span>}
      </span>
      {right !== undefined && right !== null && <span className={css.value} data-cut>{right}</span>}
      {busy && <span className={css.ring} aria-hidden="true" />}
    </>
  );
  return (
    <div className={css.row} data-absent={absent ? true : undefined} data-danger={danger || undefined} data-selected={selected || undefined}>
      {onClick && !absent
        ? <button type="button" className={css.main} aria-busy={busy || undefined} aria-current={selected || undefined}
            onClick={() => { if (!busy) void run(onClick); }}>{body}</button>
        : <div className={css.main}>{body}</div>}
      {end && !absent && <div className={css.end}>{end}</div>}
    </div>
  );
}

export type ToggleProps = {
  checked: boolean; onChange: (on: boolean) => unknown; label: string; disabled?: boolean; busy?: boolean;
};

/** While the PC has not confirmed, the knob works; it moves only when `checked` does. */
export function Toggle({ checked, onChange, label, disabled, busy }: ToggleProps) {
  const [working, run] = useBusy();
  const on = busy || working;
  return (
    <button type="button" role="switch" className={css.switch} aria-checked={checked} aria-label={label} aria-busy={on || undefined}
      disabled={disabled} onClick={() => { if (on) return; haptic('light'); void run(() => onChange(!checked)); }}>
      <span className={css.track}><span className={css.knob} data-busy={on || undefined} /></span>
    </button>
  );
}

/** One or two words about a thing: root, security, 60 s. */
export function Badge({ children, tone = 'plain' }: { children: ReactNode; tone?: 'plain' | 'line' | 'danger' }) {
  return <span className={css.badge} data-tone={tone}>{children}</span>;
}

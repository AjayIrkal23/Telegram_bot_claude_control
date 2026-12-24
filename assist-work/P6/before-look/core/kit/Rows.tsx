import { IconChevronRight } from '@tabler/icons-react';
import { useId, type ReactNode } from 'react';
import { haptic } from '../telegram/haptic.ts';
import type { IconType } from '../types/area.ts';
import css from './rows.module.css';
import { useBusy } from './useBusy.ts';

/** A card with rows. `title` stands above it, `note` one line below. */
export function Section({ title, note, action, children }: { title?: string; note?: ReactNode; action?: ReactNode; children?: ReactNode }) {
  const id = useId();
  return (
    <section className={css.section} aria-labelledby={title ? id : undefined}>
      {(title || action) && <div className={css.heading}>{title && <h2 id={id}>{title}</h2>}{action}</div>}
      <div className={css.card} data-card>{children}</div>
      {note && <p className={css.note}>{note}</p>}
    </section>
  );
}

export type RowProps = {
  title: ReactNode; note?: ReactNode; value?: ReactNode; icon?: IconType;
  /** What stands at the left in place of an icon. */
  lead?: ReactNode;
  /** A control of its own at the right end: a switch, a button. */
  end?: ReactNode;
  /** The whole row is the button. */
  onClick?: () => unknown;
  /** Why it cannot be used here. The row stays, greyed, with this sentence. */
  absent?: string | null;
  danger?: boolean; selected?: boolean; mono?: boolean;
};

export function Row({ title, note, value, icon: Icon, lead, end, onClick, absent, danger, selected, mono }: RowProps) {
  const [busy, run] = useBusy();
  const body = (
    <>
      {Icon ? <span className={css.icon}><Icon size={22} stroke={1.7} aria-hidden="true" /></span> : lead}
      <span className={css.texts}>
        <span className={css.title} data-mono={mono || undefined}>{title}</span>
        {(absent || note) && <span className={css.sub}>{absent ?? note}</span>}
      </span>
      {value !== undefined && value !== null && <span className={css.value} data-cut>{value}</span>}
      {onClick && !end && !absent && <IconChevronRight className={css.chevron} size={18} stroke={2} aria-hidden="true" />}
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

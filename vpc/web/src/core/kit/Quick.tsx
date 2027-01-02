import { getAreas } from '../state/app.ts';
import { usePc, useSession } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { haptic } from '../telegram/haptic.ts';
import type { IconType } from '../types/area.ts';
import { Button } from './Button.tsx';
import css from './quick.module.css';
import { useBusy } from './useBusy.ts';

/** The quick switches of all areas for this PC, by their order: those whose `caps` it has, and for Home those meant for it. */
export function QuickGrid({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const { caps } = useSession();
  const parts = getAreas().flatMap((area) => (area.quick ?? []).map((quick) => ({ ...quick, id: `${area.id}${quick.order}` })))
    .filter(({ needs, home }) => (needs ?? []).every((name) => Boolean(caps[name]))
      && (where === 'overview' || home === 'all' || home === (pc.shared ? 'shared' : 'own')))
    .sort((a, b) => a.order - b.order);
  const drawn = (some: typeof parts) => <div className={css.grid}>{some.map(({ id, Component }) => <Component key={id} where={where} />)}</div>;
  return (
    <div className={css.both} role="group" aria-label="Quick switches">
      {drawn(parts.filter(({ order }) => order < BUTTONS))}
      {drawn(parts.filter(({ order }) => order >= BUTTONS))}
    </div>
  );
}

/** From this order on they are buttons, Screens off and Lock (ui-overview.md 2). They stand apart: one of two fell into the hole that an odd number of switches leaves. */
const BUTTONS = 70;

export type QuickSwitchProps = {
  /** Not drawn: the label says what it is. */
  icon: IconType; iconOn?: IconType;
  label: string; on?: boolean; disabled?: boolean; where: 'overview' | 'home';
  /** Without a switch: what stands at its end. `undefined`: not known yet, drawn as the bar of something that loads; '' for nothing. */
  value?: string;
  /** Switches it; without it the row opens `to`. */
  onToggle?: () => unknown;
  /** Its page, behind the name. */
  to?: string[];
  /** "60 s": it can cut the link and goes back by itself. */
  badge?: string;
};

/** One quick switch: the name opens its page, the switch switches. What only happens once (Lock) is a button. Every area draws its own with this, so that they match. */
export function QuickSwitch({ label, value, on, disabled, onToggle, to, badge }: QuickSwitchProps) {
  const [busy, run] = useBusy();
  if (!onToggle) {
    return (
      <div className={css.quick}>
        <button type="button" className={css.name} onClick={() => { haptic('light'); if (to) go(to); }}>
          <span className={css.label} data-cut>{label}</span>
          {value ? <span className={css.value} data-cut>{value}</span> : value === undefined && <i className={css.unknown} aria-hidden="true" />}
        </button>
      </div>
    );
  }
  if (!to) return <div className={css.quick} data-once><Button wide disabled={disabled} onClick={onToggle}>{label}</Button></div>;
  return (
    <div className={css.quick}>
      <button type="button" className={css.name} aria-label={`Open ${label}`} title={value} onClick={() => go(to)}>
        <span className={css.label} data-cut>{label}</span>
        {badge && <span className={css.badge}>{badge}</span>}
      </button>
      <button type="button" className={css.switch} disabled={disabled} aria-pressed={Boolean(on)} aria-busy={busy || undefined}
        onClick={() => { if (busy) return; haptic('light'); void run(onToggle); }}>
        <span className="vh"><span>{label}</span>{badge && <span>{badge}</span>}{value && <span>{value}</span>}</span>
        <span className={css.track}><i /></span>
      </button>
    </div>
  );
}

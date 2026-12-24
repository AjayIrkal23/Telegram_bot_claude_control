import { IconChevronRight } from '@tabler/icons-react';
import { getAreas } from '../state/app.ts';
import { usePc, useSession } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { haptic } from '../telegram/haptic.ts';
import type { IconType } from '../types/area.ts';
import css from './quick.module.css';
import { useBusy } from './useBusy.ts';

/** The quick switches of all areas for this PC, by their order: those whose `caps` it has, and on Home those meant for it. */
export function QuickGrid({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const { caps } = useSession();
  const parts = getAreas().flatMap((area) => (area.quick ?? []).map((quick) => ({ ...quick, id: `${area.id}${quick.order}` })))
    .filter(({ needs, home }) => (needs ?? []).every((name) => Boolean(caps[name]))
      && (where === 'overview' || home === 'all' || home === (pc.shared ? 'shared' : 'own')))
    .sort((a, b) => a.order - b.order);
  return (
    <div className={css.grid} data-where={where} role="group" aria-label="Quick switches">
      {parts.map(({ id, Component }) => <Component key={id} where={where} />)}
    </div>
  );
}

export type QuickSwitchProps = {
  icon: IconType;
  /** The filled variant, for "on". */
  iconOn?: IconType;
  label: string; value?: string; on?: boolean; disabled?: boolean; where: 'overview' | 'home';
  /** Switches it; without it the body opens `to`. */
  onToggle?: () => unknown;
  /** The page behind the chevron. On Home, where there is no room for two targets, the body goes there when there is no `onToggle`. */
  to?: string[];
  /** "60 s": it can cut the link and goes back by itself. */
  badge?: string;
};

/** One quick switch: the body switches, the chevron opens the page. Every area draws its own with this, so that they match. */
export function QuickSwitch({ icon, iconOn, label, value, on, disabled, where, onToggle, to, badge }: QuickSwitchProps) {
  const [busy, run] = useBusy();
  const Icon = on && iconOn ? iconOn : icon;
  const open = () => { if (to) go(to); };
  return (
    <div className={css.quick} data-on={on || undefined} data-where={where}>
      <button type="button" className={css.body} disabled={disabled} aria-pressed={onToggle ? Boolean(on) : undefined} aria-busy={busy || undefined}
        onClick={() => { if (busy) return; haptic('light'); if (onToggle) void run(onToggle); else open(); }}>
        <span className={css.icon}>{busy ? <span className={css.ring} /> : <Icon size={22} stroke={1.7} aria-hidden="true" />}</span>
        <span className={css.texts}>
          <span className={css.first}>
            <span className={css.label} data-cut={where === 'overview' || undefined}>{label}</span>
            {badge && <span className={css.badge}>{badge}</span>}
          </span>
          {value && <span className={css.value} data-cut>{value}</span>}
        </span>
      </button>
      {to && where === 'overview' && (
        <button type="button" className={css.more} aria-label={`Open ${label}`} onClick={open}>
          <IconChevronRight size={18} stroke={2} aria-hidden="true" />
        </button>
      )}
    </div>
  );
}

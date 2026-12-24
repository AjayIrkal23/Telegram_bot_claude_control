import type { ReactNode } from 'react';
import type { IconType } from '../types/area.ts';
import css from './figures.module.css';

const TICKS = 20;
const DANGER_FROM = 18;      // the ticks above 90 %

/** 20 ticks in the line colour, those above 90 % in the danger colour. The number always stands beside it: pass it as `text`. */
export function Meter({ value, label, text }: { value: number | null; label: string; text?: string }) {
  const filled = value === null ? 0 : Math.max(value > 0 ? 1 : 0, Math.round((Math.min(100, value) / 100) * TICKS));
  return (
    <span className={css.meter} role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(value ?? 0)}
      aria-valuetext={text ?? (value === null ? 'not known' : `${Math.round(value)} %`)}>
      {Array.from({ length: TICKS }, (_, i) => (
        <i key={i} data-on={i < filled || undefined} data-high={i >= DANGER_FROM || undefined} />
      ))}
    </span>
  );
}

/** The last 60 seconds of one or two rates, on one scale. The second line is dashed. */
export function Spark({ values, second, label, height = 28 }: { values: number[]; second?: number[]; label: string; height?: number }) {
  const top = Math.max(1, ...values, ...(second ?? []));
  const line = (points: number[]) => {
    const start = 60 - points.length;
    return points.slice(-60).map((value, i) => `${Math.max(0, start) + i},${(28 - (value / top) * 26).toFixed(1)}`).join(' ');
  };
  return (
    <svg className={css.spark} viewBox="0 0 59 30" preserveAspectRatio="none" height={height} role="img" aria-label={label}>
      <polyline points={line(values)} />
      {second && <polyline points={line(second)} data-second />}
    </svg>
  );
}

export type TileProps = {
  label: string; value: ReactNode; unit?: string; note?: ReactNode; icon?: IconType; children?: ReactNode; onClick?: () => void;
};

/** One figure, at most 88 px high: what it is, how much, and a meter or a line below. A tap opens its page. */
export function Tile({ label, value, unit, note, icon: Icon, children, onClick }: TileProps) {
  const body = (
    <>
      <span className={css.top}>
        {Icon && <Icon size={16} stroke={1.8} aria-hidden="true" />}
        <span className={css.label} data-cut>{label}</span>
        {note !== undefined && <span className={css.note}>{note}</span>}
      </span>
      <span className={css.value}>{value}{unit && <small> {unit}</small>}</span>
      {children}
    </>
  );
  return onClick
    ? <button type="button" className={css.tile} onClick={onClick}>{body}</button>
    : <div className={css.tile}>{body}</div>;
}

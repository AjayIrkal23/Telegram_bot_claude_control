import type { CSSProperties, ReactNode } from 'react';
import type { IconType } from '../types/area.ts';
import css from './figures.module.css';

/** How full it is, as a line of 2 px. The number always stands beside it: pass it as `text`. */
export function Meter({ value, label, text }: { value: number | null; label: string; text?: string }) {
  return (
    <span className={css.meter} role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(value ?? 0)}
      aria-valuetext={text ?? (value === null ? 'not known' : `${Math.round(value)} %`)}>
      <i style={{ '--full': `${Math.min(100, Math.max(0, value ?? 0))}%` } as CSSProperties} />
    </span>
  );
}

export type SparkProps = {
  values: number[]; second?: number[]; label: string; height?: number;
  /** How many values the width holds; the newest stands at the right end. */
  room?: number;
  /** The end of the scale. Without it the highest value: then the line shows when, not how much. */
  most?: number;
};

/** The course of one or two rates, on one scale. The second line is dashed. */
export function Spark({ values, second, label, height = 28, room = 60, most }: SparkProps) {
  const top = most ?? Math.max(1, ...values, ...(second ?? []));
  const line = (points: number[]) => {
    const shown = points.slice(-room);
    return shown.map((value, i) => `${room - shown.length + i},${(29 - (Math.min(value, top) / top) * 28).toFixed(2)}`).join(' ');
  };
  return (
    <svg className={css.spark} viewBox={`0 0 ${room - 1} 30`} preserveAspectRatio="none" height={height} role="img" aria-label={label}>
      <polyline points={line(values)} />
      {second && <polyline points={line(second)} data-second />}
    </svg>
  );
}

export type TileProps = {
  label: string; value: ReactNode; unit?: string; note?: ReactNode;
  /** Not drawn: the label says what it is. */
  icon?: IconType;
  children?: ReactNode; onClick?: () => void;
};

/** One figure as a row of a table: what it is, and how much. A tap opens its page. */
export function Tile({ label, value, unit, note, children, onClick }: TileProps) {
  const body = (
    <>
      <span className={css.top}>
        <span className={css.label} data-cut>{label}</span>
        {note !== undefined && <span className={css.note}>{note}</span>}
        <span className={css.value}>{value}{unit && ` ${unit}`}</span>
      </span>
      {children}
    </>
  );
  return onClick
    ? <button type="button" className={css.tile} onClick={onClick}>{body}</button>
    : <div className={css.tile}>{body}</div>;
}

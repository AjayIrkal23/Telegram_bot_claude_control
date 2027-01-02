import { formatBytes } from '../../core/index.ts';
import type { Disk } from '../system/types.ts';

/** As `df` counts it: what is used of what a user can fill, rounded up. */
export const diskPct = ({ used, total, avail }: Disk): number => {
  const whole = avail === undefined ? total : used + avail;
  return whole > 0 ? Math.ceil((100 * used) / whole) : 0;
};

export const degrees = (value: number | null | undefined): string => (value === null || value === undefined ? '—' : `${Math.round(value)} °C`);
export const percent = (value: number | null | undefined): string => (value === null || value === undefined ? '—' : `${Math.round(value)} %`);

/** A line of several things: what the PC did not send falls away. */
export const parts = (...texts: (string | null | undefined)[]): string => texts.filter(Boolean).join(', ');

/** "14 of 30 GB": the unit once. */
export function usedOf(used: number, total: number): string {
  const [whole, unit] = formatBytes(total).split(' ');
  const [part, mine] = formatBytes(used).split(' ');
  return `${mine === unit ? part : `${part} ${mine}`} of ${whole} ${unit}`;
}

/** Megabytes a second, one decimal below 10, for the narrow tile. */
export const mega = (bytes: number): string => {
  const value = bytes / 1024 ** 2;
  return value < 9.95 ? value.toFixed(1) : String(Math.round(value));
};

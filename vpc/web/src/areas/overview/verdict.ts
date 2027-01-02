import { formatBytes } from '../../core/index.ts';
import { freeOf, troublesOf, wordsOf, type Readings } from '../../core/pages/needs.ts';
import type { Disk } from '../system/types.ts';
import { diskPct } from './figures.ts';

/** `warn`: waiting makes it worse, so it has the colour of "this needs you", as on Home. */
export type Finding = { text: string; to: string[]; note?: string; warn?: boolean };
export type Facts = Readings<Disk> & { job?: string; progress?: number | null };

/** What needs him, in the order of ui-overview.md 1. `to` is the page of the PC that shows more. */
export function findings({ job, progress, ...readings }: Facts): Finding[] {
  const out: Finding[] = troublesOf(readings).map((one) => {
    const { to, warn } = one;
    if (one.kind === 'disk') return { text: `${one.disk.mount} is ${diskPct(one.disk)}\u00a0% full`, note: `${formatBytes(freeOf(one.disk))} free`, to, warn };
    if (one.kind === 'hot') return { text: `${one.label} at ${Math.round(one.c)} °C`, to, warn };
    return { ...wordsOf(one), to, warn };
  });
  if (job) out.push({ text: 'A job is running', note: typeof progress === 'number' ? `${Math.round(100 * progress)} %` : undefined, to: ['settings', 'activity'] });
  return out;
}

import type { Disk } from '../system/types.ts';
import { diskPct } from './figures.ts';

export type Finding = { text: string; to: string[] };
export type Facts = {
  reboot?: string[]; failed?: number; disks?: Disk[]; temps?: { label: string; c: number }[]; updates?: number; guard?: string;
  job?: string;
};

const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;

/** What needs him, in the order of ui-overview.md 1. `to` is the page of the PC that shows more. */
export function findings({ reboot, failed, disks, temps, updates, guard, job }: Facts): Finding[] {
  const out: Finding[] = [];
  if (reboot?.length) out.push({ text: 'A restart is due', to: ['settings', 'updates'] });
  if (failed) out.push({ text: many(failed, 'failed service'), to: ['settings', 'services'] });
  disks?.filter((disk) => diskPct(disk) > 90).forEach((disk) => out.push({ text: `${disk.mount} is ${diskPct(disk)} % full`, to: ['overview', 'disks'] }));
  const hot = temps?.filter(({ c }) => c > 90).sort((a, b) => b.c - a.c)[0];
  if (hot) out.push({ text: `${hot.label} at ${Math.round(hot.c)} °C`, to: ['overview', 'disks'] });
  if (updates) out.push({ text: many(updates, 'update'), to: ['settings', 'updates'] });
  if (guard === 'locked') out.push({ text: 'Face Guard is locked', to: ['settings', 'guard'] });
  if (job) out.push({ text: 'A job is running', to: ['settings', 'activity'] });
  return out;
}

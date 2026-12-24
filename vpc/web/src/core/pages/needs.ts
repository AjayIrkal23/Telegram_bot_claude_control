import { formatBytes, formatDuration } from '../lib/format.ts';
import type { ClaudeSession, Live, Need, OpenTerminal, Slow, Term, Updates } from '../types/home.ts';
import type { PcName } from '../types/pc.ts';

const FULL = 0.9;
const HOT = 90;

export type Seen = {
  slow?: Slow | null; live?: Live | null; updates?: Updates | null; reboot?: string[]; failed?: number; guard?: string;
  /** The page of this PC does not know this phone yet: while the first PC is off, nothing of this one can be reached. */
  own?: { first: PcName } | null;
};

const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;
/** As `df` counts it: what a user can still fill. */
export const freeOf = ({ total, used, avail }: Slow['disks'][number]): number => avail ?? total - used;
/** "9 GB", not "9.0 GB": how much is left needs no tenth. */
export const room = (bytes: number): string => formatBytes(bytes).replace('.0 ', ' ');

/** What waits for him on this PC. What costs something stands first, and only that has a colour. */
export function needsOf(pc: PcName, { slow, live, updates, reboot, failed, guard, own }: Seen): Need[] {
  const out: Need[] = [];
  const add = (text: string, note: string, path: string[], warn = false) => out.push({ pc, text, note: [pc, note].filter(Boolean).join(', '), path: [pc, ...path], warn });
  for (const disk of slow?.disks ?? []) {
    const free = freeOf(disk);
    if (disk.used / Math.max(1, disk.used + free) > FULL) add('Disk almost full', `${disk.mount === '/' ? '' : `${disk.mount}, `}${room(free)} left`, ['overview', 'disks'], true);
  }
  const temps = [...(slow?.temps ?? []), ...(live?.gpu ?? []).flatMap(({ name, temp_c }) => (temp_c === null ? [] : [{ label: name, c: temp_c }]))];
  const [hot] = temps.filter(({ c }) => c > HOT).sort((a, b) => b.c - a.c);
  if (hot) add(`${Math.round(hot.c)} °C`, hot.label, ['overview', 'disks'], true);
  if (failed) add(many(failed, 'failed service'), '', ['settings', 'services'], true);
  if (guard === 'locked') add('Face Guard is locked', '', ['settings', 'guard'], true);
  if (reboot?.length) add('A restart is due', '', ['settings', 'updates']);
  const count = updates ? updates.apt.length + updates.snap.length + updates.firmware.length : 0;
  const security = updates?.apt.filter((row) => row.security).length ?? 0;
  if (count) add(many(count, 'update'), security ? `${security} for security` : '', ['settings', 'updates']);
  if (own) add(`Not ready for when ${own.first} is off`, '', ['settings', 'paired']);
  return out;
}

const SHELL = /^-?(zsh|bash|sh|fish|dash|pwsh|powershell|cmd)(\.exe)?$/i;
/** His own folder is "~", as every shell writes it. */
const brief = (folder: string): string => folder.replace(/^(\/home\/[^/]+|[A-Z]:\\Users\\[^\\]+)/i, '~');

/** The open terminals, the newest first, and the sessions of Claude, which are terminals too. */
export function terminalsOf(pc: PcName, terms: Term[], sessions: ClaudeSession[], now = Date.now() / 1000): OpenTerminal[] {
  return [
    ...sessions.filter(({ dead }) => !dead).map(({ key, label, folder }) => ({ pc, id: `c${key}`, title: label, root: false, folder: brief(folder), says: 'Claude' })),
    ...[...terms].sort((a, b) => b.created - a.created).map(({ id, title, root, folder, command, created, dead }) => ({
      pc, id, title, root, folder: brief(folder), says: dead ? 'ended' : SHELL.test(command) ? 'idle' : formatDuration(now - created).split(' ').slice(0, 2).join(' '),
    })),
  ];
}

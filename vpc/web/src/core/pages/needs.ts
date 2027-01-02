import { formatBytes, formatDuration } from '../lib/format.ts';
import type { ClaudeSession, Live, Need, OpenTerminal, Slow, Term, Updates } from '../types/home.ts';
import type { PcName } from '../types/pc.ts';

const FULL = 0.9;
const HOT = 90;

export type Seen = {
  slow?: Slow | null; live?: Live | null; updates?: Updates | null; reboot?: string[]; failed?: number; guard?: string; gnome?: boolean;
  /** The page of this PC does not know this phone yet: while the first PC is off, nothing of this one can be reached. */
  own?: { first: PcName } | null;
};

const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;
/** As `df` counts it: what a user can still fill. */
export const freeOf = ({ total, used, avail }: Slow['disks'][number]): number => avail ?? total - used;
/** "9 GB", not "9.0 GB": how much is left needs no tenth. */
export const room = (bytes: number): string => formatBytes(bytes).replace('.0 ', ' ');

/** `to`: the page of this sensor, where it is not the one of the disks, on which the sensors stand. */
export type Heat = { label: string; c: number; to?: string[] };
export type Readings<D = Slow['disks'][number]> = {
  reboot?: string[]; failed?: number; disks?: D[]; temps?: Heat[]; updates?: number; security?: number; guard?: string;
  /** False: a PC without a desktop, which has no page of Face Guard to go to. */
  gnome?: boolean;
};
export type Trouble<D = Slow['disks'][number]> = { to: string[]; warn?: boolean } & (
  | { kind: 'restart' }
  | { kind: 'guard' }
  | { kind: 'failed'; n: number }
  | { kind: 'disk'; disk: D }
  | { kind: 'hot'; label: string; c: number }
  | { kind: 'updates'; n: number; security: number }
);

/** Every sensor: those of the PC, and each graphics card, which has a page of its own. */
export const heatsOf = (temps: Heat[] = [], cards: { name: string; temp_c: number | null }[] = []): Heat[] =>
  [...temps, ...cards.flatMap(({ name, temp_c }) => (temp_c === null ? [] : [{ label: name, c: temp_c, to: ['overview', 'gpu'] }]))];

export const waitingOf = (updates?: Updates | null): { updates?: number; security?: number } =>
  (updates ? { updates: updates.apt.length + updates.snap.length + updates.firmware.length, security: updates.apt.filter((row) => row.security).length } : {});

/** What of a PC needs him, found once for Home and for the first line of its overview, in the order of ui-overview.md 1. */
export function troublesOf<D extends Slow['disks'][number]>({ reboot, failed, disks, temps, updates, security = 0, guard, gnome }: Readings<D>): Trouble<D>[] {
  const out: Trouble<D>[] = [];
  if (reboot?.length) out.push({ kind: 'restart', to: ['settings', 'updates'] });
  if (failed) out.push({ kind: 'failed', n: failed, to: ['settings', 'services'], warn: true });
  for (const disk of disks ?? []) {
    if (disk.used / Math.max(1, disk.used + freeOf(disk)) > FULL) out.push({ kind: 'disk', disk, to: ['overview', 'disks'], warn: true });
  }
  const [hot] = (temps ?? []).filter(({ c }) => c > HOT).sort((a, b) => b.c - a.c);
  if (hot) out.push({ kind: 'hot', label: hot.label, c: hot.c, to: hot.to ?? ['overview', 'disks'], warn: true });
  if (updates) out.push({ kind: 'updates', n: updates, security, to: ['settings', 'updates'] });
  if (guard === 'locked' && gnome !== false) out.push({ kind: 'guard', to: ['settings', 'guard'], warn: true });
  return out;
}

/** The words that Home and the overview share. A disk and a sensor each of them says in its own. */
export function wordsOf(trouble: Exclude<Trouble, { kind: 'disk' | 'hot' }>): { text: string; note?: string } {
  if (trouble.kind === 'restart') return { text: 'A restart is due' };
  if (trouble.kind === 'guard') return { text: 'Face Guard is locked' };
  if (trouble.kind === 'failed') return { text: many(trouble.n, 'failed service') };
  return { text: many(trouble.n, 'update'), note: trouble.security ? `${trouble.security} for security` : undefined };
}

/** On Home what costs something stands first. */
const AT_HOME: Trouble['kind'][] = ['disk', 'hot', 'failed', 'guard', 'restart', 'updates'];

/** What waits for him on this PC, as Home says it; only what costs something has a colour. */
export function needsOf(pc: PcName, { slow, live, updates, reboot, failed, guard, gnome, own }: Seen): Need[] {
  const out: Need[] = [];
  const add = (text: string, note: string, path: string[], warn = false) => out.push({ pc, text, note: [pc, note].filter(Boolean).join(', '), path: [pc, ...path], warn });
  const found = troublesOf({ reboot, failed, guard, gnome, disks: slow?.disks, temps: heatsOf(slow?.temps, live?.gpu), ...waitingOf(updates) });
  for (const one of found.sort((a, b) => AT_HOME.indexOf(a.kind) - AT_HOME.indexOf(b.kind))) {
    if (one.kind === 'disk') add('Disk almost full', `${room(freeOf(one.disk))} left${one.disk.mount === '/' ? '' : `, ${one.disk.mount}`}`, one.to, true);
    else if (one.kind === 'hot') add(`${Math.round(one.c)} °C`, one.label, one.to, true);
    else {
      const { text, note = '' } = wordsOf(one);
      add(text, note, one.to, one.warn);
    }
  }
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

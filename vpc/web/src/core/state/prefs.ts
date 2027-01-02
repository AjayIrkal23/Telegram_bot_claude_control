import { asVpcError } from '../net/error.ts';
import { freePrefs } from '../net/state.ts';
import { setHaptics } from '../telegram/haptic.ts';
import type { Link } from '../types/link.ts';
import { getLinks } from './app.ts';
import { toast } from './overlays.ts';
import { store } from './store.ts';

/** What he set in the app, kept on the PCs (`vpc.prefs.set`), so that phone and computer share it. */
const mine = store<Record<string, unknown>>({});
let changedHere: Record<string, unknown> = {};
/** What a PC does not have yet, because it was away or locked when he set it. */
const owed = new WeakMap<Link, Set<string>>();

/** What the PCs give now, and over it what was changed on this device since it started. */
function load(): void {
  const given = getLinks().flatMap((link) => Object.entries(link.get().ready?.prefs ?? {}));
  mine.set({ ...Object.fromEntries(given), ...changedHere });
  setHaptics(mine.get().haptics !== false);
}

const owe = (link: Link, key: string) => { owed.set(link, (owed.get(link) ?? new Set()).add(key)); };

/** Only what is still kept here: a lock forgets the rest. */
function pay(link: Link): void {
  const keys = owed.get(link);
  const { state, unlocked } = link.get();
  if (!keys || state !== 'ready' || !unlocked) return;
  owed.delete(link);
  keys.forEach((key) => { if (key in changedHere) void save(link, key, changedHere[key]); });
}

/** Before its unlock a PC gives only what a locked page needs, after it everything. A lock takes that back, with what was changed here. */
export function followPrefs(link: Link): void {
  let given = link.get().ready?.prefs;
  let open = link.get().unlocked;
  link.subscribe(() => {
    const { ready, unlocked } = link.get();
    const locked = open && !unlocked;
    open = unlocked;
    pay(link);
    if (!locked && ready?.prefs === given) return;
    given = ready?.prefs;
    if (locked) changedHere = freePrefs(changedHere);   // a PC that is still unlocked has it too
    load();
  });
}

export const getPref = <T>(key: string, otherwise: T): T => (mine.get()[key] as T | undefined) ?? otherwise;
export const usePref = <T>(key: string, otherwise: T): T => (mine.use()[key] as T | undefined) ?? otherwise;

/** Shown at once, and kept on every PC: on one that is away or locked as soon as it is unlocked again. */
export function setPref(key: string, value: unknown): void {
  changedHere[key] = value;
  mine.set((old) => ({ ...old, [key]: value }));
  if (key === 'haptics') setHaptics(value !== false);
  for (const link of getLinks()) if (link.get().unlocked) void save(link, key, value); else owe(link, key);
}

/** A no that does not pass is said, or the setting would be lost without a word. */
const save = (link: Link, key: string, value: unknown) =>
  link.request('vpc.prefs.set', { key, value: JSON.stringify(value) }).catch((error) => {
    const { code, msg } = asVpcError(error);
    if (code === 'offline' || code === 'locked') owe(link, key);
    else toast(`${link.pc.name} did not keep this setting. ${msg}`.trim(), 'warn', link.pc.name);
  });

import { setHaptics } from '../telegram/haptic.ts';
import type { Link } from '../types/link.ts';
import { getLinks } from './app.ts';
import { store } from './store.ts';

/** What he set in the app, kept on the PCs (`vpc.prefs.set`), so that phone and computer share it. */
const mine = store<Record<string, unknown>>({});
const changedHere = new Set<string>();

/** The PC sends each value back as it was stored, which is JSON text. */
function read(value: unknown): unknown {
  if (typeof value !== 'string') return value;
  try { return JSON.parse(value); } catch { return value; }
}

/** Taken over from each PC whenever it connects; what was changed on this device since it started stays. */
export function loadPrefs(prefs: Record<string, unknown>): void {
  const found = Object.entries(prefs).filter(([key]) => !changedHere.has(key)).map(([key, value]) => [key, read(value)]);
  mine.set((old) => ({ ...old, ...Object.fromEntries(found) }));
  setHaptics(mine.get().haptics !== false);
}

export const getPref = <T>(key: string, otherwise: T): T => (mine.get()[key] as T | undefined) ?? otherwise;
export const usePref = <T>(key: string, otherwise: T): T => (mine.use()[key] as T | undefined) ?? otherwise;

/** Shown at once, and kept on every PC that is unlocked. A locked one gets it with the next change. */
export function setPref(key: string, value: unknown): void {
  changedHere.add(key);
  mine.set((old) => ({ ...old, [key]: value }));
  if (key === 'haptics') setHaptics(value !== false);
  for (const link of getLinks()) if (link.get().unlocked) void save(link, key, value);
}

const save = (link: Link, key: string, value: unknown) =>
  link.request('vpc.prefs.set', { key, value: JSON.stringify(value) }).catch(() => {});

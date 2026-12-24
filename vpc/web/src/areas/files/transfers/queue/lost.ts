import { store } from '../../../../core/state/store.ts';
import type { Ref } from '../../types/files.ts';
import type { Batch, Copy, Item } from '../types.ts';

/**
 * What was still to go when the app was closed. The browser gives up its hold of a chosen file with the page, and a phone closes an app without asking. So the
 * page notes how many files were on their way and where to, never what is in them, and the next start says so with one next step. `folder`: they lay in this
 * folder, so he has to choose the folder. `from`: a copy to the other PC of which not all was handed over; then `dir` is where the files lie.
 */
export type Lost = { id: string; pc: string; dir: Ref; root: boolean; n: number; name: string; folder?: boolean; from?: string };

const PREFIX = 'vpc-unsent:';
const MINE = PREFIX + crypto.randomUUID();
const DELAY_MS = 500;
export const lost = store<Lost[]>([]);

type Now = { items: Item[]; batches: Batch[]; copies: Copy[] };
type Kept = { item: (item: Item) => boolean; copy: (copy: Copy) => boolean };

/** What this page has on its way itself. Shared files stand in a database of their own and go on by themselves. */
function unsent({ items, batches, copies }: Now, { item, copy }: Kept): Lost[] {
  return [
    ...batches.flatMap(({ id, pc, dir, root }) => {
      const mine = items.filter((one) => one.batch === id && item(one) && !one.shared);
      if (!mine.length) return [];
      const deep = mine.find((one) => one.dir.path !== dir.path);
      const folder = deep?.dir.path.slice(dir.path.length).split(/[\\/]/).find(Boolean);
      return [{ id: crypto.randomUUID(), pc, dir, root, n: mine.length, name: folder ?? mine[0].name, ...(folder ? { folder: true } : {}) }];
    }),
    ...copies.filter(copy).map(({ from, to, files, source }) => ({ id: crypto.randomUUID(), pc: to, from, dir: source, root: false, n: Math.max(files.length, 1), name: files[0]?.name ?? '' })),
  ];
}

let timer = 0;
let latest: (() => Lost[]) | null = null;
function write(): void {
  clearTimeout(timer);
  timer = 0;
  if (!latest) return;
  const all = [...lost.get(), ...latest()];
  try { if (all.length) localStorage.setItem(MINE, JSON.stringify(all)); else localStorage.removeItem(MINE); } catch { /* without room it is not said */ }
}
export function noteUnsent(now: () => Now, kept: Kept): void {
  latest = () => unsent(now(), kept);
  if (!timer) timer = window.setTimeout(write, DELAY_MS);
}
window.addEventListener('pagehide', write);

/** Another window of the app holds a lock with the name of its note as long as it lives. */
async function lives(): Promise<Set<string>> {
  try {
    void navigator.locks.request(MINE, () => new Promise(() => {}));
    return new Set((await navigator.locks.query()).held?.map(({ name }) => name ?? ''));
  } catch { return new Set(); }
}

/** After a start: the notes of windows that are gone. */
export async function findLost(): Promise<void> {
  const held = await lives();
  const found: Lost[] = [];
  for (const key of Object.keys(localStorage).filter((one) => one.startsWith(PREFIX) && one !== MINE && !held.has(one))) {
    try { found.push(...(JSON.parse(localStorage.getItem(key) ?? '[]') as Lost[]).filter(({ pc, dir, n }) => typeof pc === 'string' && typeof dir?.path === 'string' && n > 0)); } catch { /* no note of ours */ }
    localStorage.removeItem(key);
  }
  if (found.length) { lost.set((old) => [...old, ...found]); latest ??= () => []; write(); }
}

/** He has chosen them again, or knows it now. */
export function forgetLost(id?: string): void {
  lost.set((old) => (id ? old.filter((one) => one.id !== id) : []));
  latest ??= () => [];
  write();
}

import { keep } from '../../../../core/index.ts';
import { store } from '../../../../core/state/store.ts';
import type { Ref } from '../../types/files.ts';
import type { Batch, Copy, Item } from '../types.ts';

/**
 * What was still to go when the app was closed. The browser gives up its hold of a chosen file with the page, and a phone closes an app without asking. So the
 * page notes how many files were on their way and where to, never what is in them, and the next start says so with one next step. `folder`: they lay in this
 * folder, so he has to choose the folder. `from`: a copy to the other PC that was not finished; then `dir` is where the files lie. `begun`: the source had
 * taken it over, so `n` and `name` are of what had not arrived.
 */
export type Lost = { id: string; pc: string; dir: Ref; root: boolean; n: number; name: string; folder?: boolean; from?: string; begun?: boolean };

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
      // One note for each folder that he let go and one for the files beside them: under the first folder alone the others stood nowhere.
      const tops = new Map<string, Item[]>();
      for (const one of items) {
        if (one.batch !== id || !item(one) || one.shared) continue;
        const top = one.dir.path.slice(dir.path.length).split(/[\\/]/).find(Boolean) ?? '';
        const some = tops.get(top);
        if (some) some.push(one); else tops.set(top, [one]);
      }
      return [...tops].map(([top, mine]) => ({ id: crypto.randomUUID(), pc, dir, root, n: mine.length, name: top || (mine[0].was ?? mine[0].name), ...(top ? { folder: true } : {}) }));
    }),
    ...copies.filter(copy).flatMap(({ from, to, files, source, rows }) => {
      // Of a copy that the source had taken over, what has arrived is not to be selected again.
      const left = rows.length ? files.filter(({ there }) => !there) : files;
      if (files.length && !left.length) return [];
      return [{ id: crypto.randomUUID(), pc: to, from, dir: source, root: false, n: Math.max(left.length, 1), name: left[0]?.name ?? '', ...(rows.length ? { begun: true } : {}) }];
    }),
  ];
}

let timer = 0;
let latest: (() => Lost[]) | null = null;
function write(): void {
  clearTimeout(timer);
  timer = 0;
  if (!latest) return;
  const all = [...lost.get(), ...latest()];
  // Under the PC whose folders they name: "forget this device" takes out what a record keeps under its name.
  const byPc: Record<string, Lost[]> = {};
  for (const one of all) (byPc[one.from ?? one.pc] ??= []).push(one);
  try { if (all.length) keep.setItem(MINE, JSON.stringify(byPc)); else keep.removeItem(MINE); } catch { /* without room it is not said */ }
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
  const keys = Array.from({ length: keep.length }, (_, i) => keep.key(i) ?? '');          // all of them before one goes
  for (const key of keys.filter((one) => one.startsWith(PREFIX) && one !== MINE && !held.has(one))) {
    try { found.push(...(Object.values(JSON.parse(keep.getItem(key) ?? '{}') ?? {}).flat() as Lost[]).filter(({ pc, dir, n }) => typeof pc === 'string' && typeof dir?.path === 'string' && n > 0)); } catch { /* no note of ours */ }
    keep.removeItem(key);
  }
  if (found.length) { lost.set((old) => [...old, ...found]); latest ??= () => []; write(); }
}

/** He has chosen them again, or knows it now. */
export function forgetLost(id?: string): void {
  lost.set((old) => (id ? old.filter((one) => one.id !== id) : []));
  latest ??= () => [];
  write();
}

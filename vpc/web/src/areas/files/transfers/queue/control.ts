import { keyOf, one, within } from '../../lib/refs.ts';
import type { Ref } from '../../types/files.ts';
import { actOn, pathsOf, reasonOf, VpcError } from '../lib/core.ts';
import { fitName, timeOf } from '../lib/names.ts';
import type { Item, Picked, Policy } from '../types.ts';
import { askAgain } from './ahead.ts';
import { insist, wake } from './pause.ts';
import { dropShares, getBatch, getItem, newId, queue, setBatch, setItem, setQueue, tellMade, underWay } from './store.ts';
import { cutItem, work } from './send.ts';
import { decide, freeName, namesIn, onItsWay } from './taken.ts';
import { roomFor } from './room.ts';

const MANY = 4;                            // folders that are made at the same time

/** What he chose, on its way into `dir`. Nothing moves before there is room for all of it and its folders are there. `shared`: ids in the database of shared files. */
export function send(picked: Picked, to: { pc: string; dir: Ref; root?: boolean }, shared: string[] = []): number {
  const { pc, dir, root = false } = to;
  const paths = pathsOf(pc);
  const batch = newId();
  // The same folder can come in two spellings only when the PC wants another name for it: then both go into one.
  const fit = new Map<string, string>();
  const fitted = (name: string): string => fit.get(name) ?? (fit.set(name, fitName(name, paths)), fit.get(name)!);
  const inside = (folders: string[]): Ref => folders.reduce((folder, name) => within(folder, { name: fitted(name) }, paths), dir);
  const used = new Map<string, Set<string>>();
  const usedIn = (folder: Ref): Set<string> => used.get(keyOf(folder)) ?? (used.set(keyOf(folder), namesIn(pc, root, folder)), used.get(keyOf(folder))!);
  const twice = onItsWay(pc, root);
  const left = [...picked.left];
  const items = picked.files.flatMap(({ file, folders }, i): Item[] => {
    const into = inside(folders);
    // Not a shared one: its place in the database is let go only when it has arrived.
    if (!shared[i] && twice(into, file)) { left.push({ name: [...folders, file.name].join('/'), why: 'it is on its way already' }); return []; }
    const name = freeName(fitted(file.name), usedIn(into));
    usedIn(into).add(name);
    return [{ id: newId(), batch, pc, root, file, size: file.size, mtime: timeOf(file), dir: into, name, was: name === file.name ? undefined : file.name,
      replace: false, state: 'waits', sent: 0, error: '', shared: shared[i] }];
  });
  const some = items.length > 0 || picked.folders.length > 0;
  setQueue((old) => ({ items: [...old.items, ...items], batches: [...old.batches, { id: batch, pc, dir, root, state: some ? 'asks' : 'open', note: '', left }] }));
  if (some) void open(batch, picked.folders.map((folders) => ({ ref: inside(folders), depth: folders.length })), items.reduce((sum, { size }) => sum + size, 0));
  return batch;
}

type Folder = { ref: Ref; depth: number };
/** What a go still has to do before its files may leave. */
const waiting = new Map<number, { folders: Folder[]; size: number }>();

async function open(id: number, folders: Folder[], size: number): Promise<void> {
  const { pc, dir, root } = getBatch(id)!;
  // He has stopped all of its files, or taken it off the list. A go of empty folders has no files from the beginning.
  const over = () => { const mine = ofBatch(id); return !getBatch(id) || (mine.length > 0 && !mine.some(underWay)); };
  const tell = (why: 'again' | 'locked' | null) => setBatch(id, { note: why === 'locked' ? `Waits until ${pc} is unlocked` : why ? 'Waits for the line' : '' });
  setBatch(id, { state: 'asks' });
  waiting.set(id, { folders, size });
  try {
    const full = await insist(pc, () => roomFor({ pc, dir, root, size, batch: id }), over, tell);
    if (full) { setBatch(id, { state: 'full', note: full }); return; }
    for (const depth of [...new Set(folders.map((folder) => folder.depth))].sort((a, b) => a - b)) {            // a folder before what lies in it
      const level = folders.filter((folder) => folder.depth === depth);
      for (let at = 0; at < level.length; at += MANY) await Promise.all(level.slice(at, at + MANY).map(({ ref }) => insist(pc, () => mkdir(pc, ref, root), over, tell)));
    }
    waiting.delete(id);
    setBatch(id, { state: 'open' });
    if (!ofBatch(id).length) tellMade(pc, dir);
    work(pc);
  } catch (error) {
    const note = error instanceof VpcError && error.msg ? error.msg : `${pc} could not make the folders.`;
    setBatch(id, { state: 'failed', note });
    queue.get().items.filter((item) => item.batch === id && item.state === 'waits').forEach((item) => setItem(item.id, { state: 'failed', error: note }));
  }
}

/** One that is there is fine. When it is a file, the files that should go into it say so. */
async function mkdir(pc: string, ref: Ref, root: boolean): Promise<void> {
  try { await actOn(pc, root ? 'rfiles.mkdir' : 'files.mkdir', one('path', ref)); } catch (error) { if (reasonOf(error) !== 'exists') throw error; }
}

const ofBatch = (id: number): Item[] => queue.get().items.filter((item) => item.batch === id);

/** After "Keep both", "Replace" or "Skip". `all`: also for those of the same go whose names turn out to be taken later. */
export function answer(id: number, policy: Policy, all: boolean): void {
  const item = getItem(id);
  if (item?.state !== 'taken') return;
  if (all) setBatch(item.batch, { policy });
  (all ? ofBatch(item.batch) : [item]).filter(({ state }) => state === 'taken').forEach((one_) => decide(one_.id, policy));
  work(item.pc);
}

const PAUSES = new Set<Item['state']>(['waits', 'runs', 'checks', 'again', 'locked']);
export function pause(ids: number[]): void {
  ids.filter((id) => PAUSES.has(getItem(id)?.state ?? 'done')).forEach((id) => { setItem(id, { state: 'paused' }); cutItem(id); });
  wake();
}
export function resume(ids: number[]): void {
  const paused = ids.map(getItem).filter((item) => item?.state === 'paused').map((item) => item!);
  paused.forEach(({ id }) => setItem(id, { state: 'waits' }));
  new Set(paused.map(({ pc }) => pc)).forEach(work);
}

/** Ends it for good: what has come so far goes from the PC too. */
export function stop(ids: number[]): void {
  for (const id of ids) {
    const item = getItem(id);
    if (!item || !underWay(item)) continue;
    setItem(id, { state: 'stopped', error: '', address: undefined });
    cutItem(id);
    // 0: nothing of it is there. With a broken line the PC is told when it is back, unless he sends it again first: that goes on with the same part.
    const unsent = () => (getItem(id)?.state ?? 'stopped') !== 'stopped';
    if (item.row && item.state !== 'taken' && item.start !== 0) void insist(item.pc, () => actOn(item.pc, 'transfers.cancel', { id: item.row }), unsent, () => {}).catch(() => {});
  }
  wake();
}

/** What failed or was stopped, once more; with all that waits for room or folders of the same go. */
export function retry(ids: number[]): void {
  const items = ids.map(getItem).filter((item) => item && !underWay(item) && item.state !== 'done').map((item) => item!);
  askAgain(items.map(({ id }) => id));
  items.forEach(({ id }) => setItem(id, { state: 'waits', error: '' }));
  for (const id of new Set(items.map(({ batch }) => batch))) if (getBatch(id)?.state === 'failed') retryBatch(id);
  new Set(items.map(({ pc }) => pc)).forEach(work);
}
export function retryBatch(id: number): void {
  const kept = waiting.get(id);
  if (kept) void open(id, kept.folders, kept.size);
}
export function dropBatch(id: number): void {
  waiting.delete(id);
  dropShares(ofBatch(id));
  setQueue(({ items, batches }) => ({ items: items.filter(({ batch }) => batch !== id), batches: batches.filter((batch) => batch.id !== id) }));
}

/** Another handle of the same file, after the browser has lost the first one. */
export function chooseAgain(id: number, file: File): void {
  setItem(id, { file, size: file.size, mtime: timeOf(file), address: undefined });
  retry([id]);
}

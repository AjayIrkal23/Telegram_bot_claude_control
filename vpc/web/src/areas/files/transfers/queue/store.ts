import { holdPage } from '../../../../core/index.ts';
import { store } from '../../../../core/state/store.ts';
import { getPref, isVisible, onVisible } from '../lib/core.ts';
import { stayAwake } from '../lib/device.ts';
import type { Ref } from '../../types/files.ts';
import type { Batch, Copy, Item, State } from '../types.ts';
import { noteUnsent } from './lost.ts';

/**
 * Everything that this page has on its way, for all PCs. It outlives a change of the page, not a reload; what the PCs know of it stands in the topic
 * `transfers`. Nothing in here holds a content: an `Item` carries the browser's own handle of a file, which reads from the disk.
 */
export type Queue = { items: Item[]; batches: Batch[]; copies: Copy[] };
export const queue = store<Queue>({ items: [], batches: [], copies: [] });

const DRAW_MS = 250;
/** From here on it is drawn four times a second: each change of one file draws all of them, and with thousands the files would wait for the drawing. */
const LONG = 200;
const drawn = store(queue.get());
let next = 0;
function draw(): void { clearTimeout(next); next = 0; drawn.set(queue.get()); }
function set(change: (old: Queue) => Partial<Queue>): void {
  queue.set((old) => ({ ...old, ...change(old) }));
  if (queue.get().items.length < LONG) draw();
  else if (!next) next = window.setTimeout(draw, DRAW_MS);
}
/** The queue as the page draws it. What acts on it reads `queue`. */
export const useQueue = drawn.use;

let count = 0;
export const newId = (): number => (count += 1);

const UNDER_WAY: ReadonlySet<State> = new Set(['waits', 'runs', 'checks', 'again', 'locked', 'paused', 'taken']);
const MOVES: ReadonlySet<State> = new Set(['runs', 'checks']);
export const underWay = ({ state }: Item): boolean => UNDER_WAY.has(state);
/** Its address stays good when the PC locks itself, so it goes on (queue/ahead.ts). As root an address is good once: it goes on while it moves or has not used it. */
export const outlivesLock = (item: Item): boolean => underWay(item) && Boolean(item.address) && (!item.root || item.start !== undefined || MOVES.has(item.state));
export const copyUnderWay = ({ state }: Copy): boolean => state === 'reads' || state === 'taken' || state === 'paused' || state === 'runs';
/** A copy that was handed over goes on without the page. */
const needsPage = (copy: Copy): boolean => copyUnderWay(copy) && copy.state !== 'runs';

let release: (() => void) | null = null;
export const AWAKE = 'files.awake';

/** While something is under way no new version is offered, and closing the page asks first. While something moves, the screen stays on if he wants that. */
function follow(): void {
  const { items, copies } = queue.get();
  const some = items.some(underWay) || copies.some(needsPage);
  if (some && !release) release = holdPage();
  else if (!some && release) { release(); release = null; }
  stayAwake(isVisible() && getPref(AWAKE, true) && items.some(({ state }) => MOVES.has(state)));
  noteUnsent(queue.get, { item: underWay, copy: needsPage });
}
onVisible(follow);
/** After he has used the switch. */
export const awakeChanged = follow;

export function setQueue(change: (old: Queue) => Partial<Queue>): void {
  set(change);
  follow();
}

const patched = <T extends { id: number }>(list: T[], id: number, patch: Partial<T>): T[] => list.map((one) => (one.id === id ? { ...one, ...patch } : one));
export const getItem = (id: number): Item | undefined => queue.get().items.find((one) => one.id === id);
export const getBatch = (id: number): Batch | undefined => queue.get().batches.find((one) => one.id === id);
export const getCopy = (id: number): Copy | undefined => queue.get().copies.find((one) => one.id === id);
export function setItem(id: number, patch: Partial<Item>): void {
  moved.delete(id);
  setQueue(({ items }) => ({ items: patched(items, id, patch) }));
  if (patch.state === 'done' || patch.state === 'stopped') { const item = getItem(id); if (item) listeners.forEach((tell) => tell(item)); }
}
const listeners = new Set<(item: Item) => void>();
/** Called with each file that has arrived, was stopped, or that he takes off the list: a folder is read again, a shared file is not kept any longer. */
export const onOver = (listener: (item: Item) => void): (() => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
/** He does not want these any more. Without this a shared file would be sent again at the next start. */
export const dropShares = (items: Item[]): void => items.filter(({ shared }) => shared).forEach((item) => listeners.forEach((tell) => tell(item)));
const made = new Set<(pc: string, dir: Ref) => void>();
/** Called when the folders of a go that holds no file are made: no file will say that there is something new to see. */
export const onMade = (listener: (pc: string, dir: Ref) => void): (() => void) => { made.add(listener); return () => { made.delete(listener); }; };
export const tellMade = (pc: string, dir: Ref): void => made.forEach((tell) => tell(pc, dir));
export const setBatch = (id: number, patch: Partial<Batch>): void => setQueue(({ batches }) => ({ batches: patched(batches, id, patch) }));
export const setCopy = (id: number, patch: Partial<Copy>): void => setQueue(({ copies }) => ({ copies: patched(copies, id, patch) }));

/** How far a body is, the browser says many times a second. The page draws it four times a second: what is on view beside it keeps its frames. */
const moved = new Map<number, number>();
let timer = 0;
export function setSent(id: number, sent: number): void {
  moved.set(id, sent);
  if (timer) return;
  timer = window.setTimeout(() => {
    timer = 0;
    const now = new Map(moved);
    moved.clear();
    if (now.size) set(({ items }) => ({ items: items.map((one) => (now.has(one.id) && one.state === 'runs' ? { ...one, sent: now.get(one.id)! } : one)) }));
  }, DRAW_MS);
}

/** Takes what is over off the list of this page. `asks`: its folders are still being made. */
export function clearQueue(): void {
  dropShares(queue.get().items.filter(({ state }) => state === 'failed'));
  setQueue(({ items, batches, copies }) => {
    const left = items.filter(underWay);
    return { items: left, batches: batches.filter(({ id, state }) => state === 'full' || state === 'asks' || left.some(({ batch }) => batch === id)), copies: copies.filter(copyUnderWay) };
  });
}

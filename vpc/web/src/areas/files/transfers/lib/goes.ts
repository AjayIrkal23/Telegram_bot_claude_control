import type { Batch, Copy, Item, Row } from '../types.ts';
import type { Lost } from '../queue/lost.ts';
import { outlivesLock, underWay, type Queue } from '../queue/store.ts';
import { nameOf, says, sizes, why } from './words.ts';

/** The lists of the PCs, by name; `null` while one is locked or has not answered. */
export type Lists = Map<string, Row[] | null>;

/**
 * One thing that is on its way or was, whatever it is: what he sent in one go, a copy from one PC to the other, or a row that only a PC knows (another device
 * sends, a download runs, a copy goes on since before a reload).
 */
export type Go = {
  key: string; to?: string; from?: string;
  /** Files, and how many of them are there; bytes the same. */
  of: number; over: number; size: number; sent: number;
  state: 'moves' | 'waits' | 'paused' | 'asks' | 'full' | 'failed' | 'done';
  /** The file that is on its way now, and what there is to say about it. */
  name: string; note: string;
  /** How many go on although the PC is locked, when it is not all of them. */
  lock?: string;
  failed: number;
};

const sum = <T>(list: T[], of: (one: T) => number): number => list.reduce((all, one) => all + of(one), 0);

const number = (n: number): string => n.toLocaleString('en-GB');
/** What the lock of the PC means for these files. Nothing to say: all of them go on, or none, which each of them says itself. */
function lockOf(items: Item[]): string | undefined {
  const [left, on] = [items.filter(underWay).length, items.filter(outlivesLock).length];
  return on && on < left ? `${number(on)} of ${number(left)} go on, the rest after the unlock` : undefined;
}

/** `locked`: the PCs that want their PIN now. */
export function goOfBatch(batch: Batch, all: Item[], locked: ReadonlySet<string> = new Set()): Go {
  const items = all.filter((item) => item.batch === batch.id && item.state !== 'stopped');
  const good = items.filter(({ state }) => state !== 'failed');
  const has = (...states: Item['state'][]): Item | undefined => states.map((state) => good.find((item) => item.state === state)).find(Boolean);
  const [moving, taken, stuck, waits, paused] = [has('runs', 'checks'), has('taken'), has('again', 'locked'), has('waits'), has('paused')];
  const failed = items.length - good.length;
  const state = batch.state === 'full' ? 'full' : moving ? 'moves' : taken ? 'asks' : stuck || waits ? 'waits' : paused ? 'paused' : failed ? 'failed' : 'done';
  const now = moving ?? stuck ?? waits ?? paused ?? items[0];
  return {
    key: `b${batch.id}`, to: batch.pc, of: good.length, over: good.filter((item) => item.state === 'done').length, size: sum(good, (item) => item.size), sent: sum(good, (item) => item.sent),
    state, name: now?.name ?? '', note: batch.note || (now ? says(now, 0) : ''), failed, lock: locked.has(batch.pc) ? lockOf(items) : undefined,
  };
}

export function goOfCopy(copy: Copy, row: Row | undefined): Go {
  const { id, files, from, to, size, note } = copy;
  const there = files.filter((file) => file.there);
  const states = { reads: 'waits', taken: 'asks', runs: 'moves', stopped: 'done' } as const;
  const state = copy.state in states ? states[copy.state as keyof typeof states] : copy.state as Go['state'];
  // The PC counts what was handed over last; what came before a pause is known here.
  const live = copy.state === 'runs' ? row : undefined;
  const sent = copy.state === 'done' ? size : sum(there, (file) => file.size) + (live?.done ?? 0);
  return {
    key: `c${id}`, from, to, of: files.length, over: copy.state === 'done' ? files.length : there.length + (live?.files_done ?? 0), size, sent, state, name: live?.now ?? files[0]?.name ?? '',
    note: state === 'moves' ? sizes(sent, size) : state === 'failed' ? (/^[a-z]+$/.test(note) ? why(note, from, to) : note) : note || (state === 'waits' ? 'Getting ready' : ''),
    failed: state === 'failed' ? Math.max(1, files.filter(({ code }) => code).length) : 0,
  };
}

export function goOfRow(pc: string, row: Row): Go {
  const { id, dir, peer, files = 1, files_done = 0, size, done, now } = row;
  return {
    key: `${pc} ${id}`, ...(dir === 'up' ? { to: pc, from: peer } : { from: pc, to: peer }), of: files, over: row.state === 'done' ? files : files_done, size: size ?? done, sent: done,
    state: row.state === 'running' ? 'moves' : row.state === 'waiting' ? 'waits' : row.state === 'done' ? 'done' : 'failed', name: now ?? nameOf(row), note: size ? sizes(done, size) : '', failed: 0,
  };
}

/** Rows of the PCs that this page does not know by itself. */
export function othersOf({ items, copies }: Queue, lists: Lists): { pc: string; row: Row }[] {
  const mine = new Set([...items.map(({ pc, row }) => `${pc} ${row}`), ...copies.flatMap(({ from, to, rows }) => rows.flatMap((row) => [`${from} ${row}`, `${to} ${row}`]))]);
  const all = [...lists].flatMap(([pc, rows]) => (rows ?? []).map((row) => ({ pc, row })));
  // Both PCs note a copy. The one from which it goes says more; the other row stands only where that list is not there.
  const told = new Set(all.filter(({ row }) => row.peer && row.dir === 'down').map(({ row }) => row.id));
  return all.filter(({ pc, row }) => !mine.has(`${pc} ${row.id}`) && !(row.peer && row.dir === 'up' && told.has(row.id)));
}

export const rowOf = (copy: Copy, lists: Lists): Row | undefined => lists.get(copy.from)?.find(({ id }) => id === copy.row);

const goOfLost = ({ id, pc, from, n, name }: Lost): Go =>
  ({ key: id, to: pc, from, of: 0, over: 0, size: 0, sent: 0, state: 'failed', name, note: 'The app was closed before', failed: n });

/** All that this page has, what an earlier one could not finish, and the rows of others that move. */
export function goesOf(queue: Queue, lists: Lists, locked: ReadonlySet<string>, lost: Lost[] = []): Go[] {
  return [
    ...lost.map(goOfLost),
    ...queue.batches.map((batch) => goOfBatch(batch, queue.items, locked)).filter(({ of, failed, state }) => of || failed || state === 'waits'),
    ...queue.copies.filter(({ state }) => state !== 'stopped').map((copy) => goOfCopy(copy, rowOf(copy, lists))),
    ...othersOf(queue, lists).filter(({ row }) => row.state === 'running').map(({ pc, row }) => goOfRow(pc, row)),
  ];
}

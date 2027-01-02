import { findLink } from '../lib/core.ts';
import type { Copy, Row } from '../types.ts';
import { pause, resume, retry } from './control.ts';
import { pauseCopy, resumeCopy } from './copy.ts';
import { queue } from './store.ts';

/** What the source of a copy says of it now. */
export const rowNow = ({ from, row }: Copy): Row | undefined =>
  (findLink(from)?.topic('transfers').get().data as { rows: Row[] } | null)?.rows.find(({ id }) => id === row);

const ids = (): number[] => queue.get().items.map(({ id }) => id);
export function pauseAll(): void {
  pause(ids());
  queue.get().copies.forEach((copy) => pauseCopy(copy.id, rowNow(copy)));
}
export function goOnAll(): void {
  resume(ids());
  // With the row of now, not the one that was drawn: what arrived since then is not asked about again.
  queue.get().copies.filter(({ state }) => state === 'paused').forEach((copy) => resumeCopy(copy.id, rowNow(copy)));
}
export function retryAll(): void {
  retry(queue.get().items.filter(({ state }) => state === 'failed').map(({ id }) => id));
  queue.get().copies.filter(({ state }) => state === 'failed').forEach((copy) => resumeCopy(copy.id, rowNow(copy)));
}

import { afterEach, beforeEach, vi } from 'vitest';
import { replace } from '../../../../core/state/nav.ts';
import { pickedFiles } from '../lib/tree.ts';
import * as control from '../queue/control.ts';
import { clearQueue, queue } from '../queue/store.ts';
import type { Item, Picked } from '../types.ts';
import { line, twoPcs } from './disk.ts';

/** Both PCs of the test that runs, new for each. */
export const pcs = {} as ReturnType<typeof twoPcs>;
export const items = (): Item[] => queue.get().items;
export const ids = (): number[] => items().map(({ id }) => id);
export const states = (): string[] => items().map(({ name, state }) => `${name} ${state}`);
export const send = (picked: Picked | File[], more = {}): number => control.send(Array.isArray(picked) ? pickedFiles(picked) : picked, { pc: 'mercy', dir: { path: '/d' }, ...more });
export const online = (): boolean => window.dispatchEvent(new Event('online'));

const really = globalThis.setTimeout;
/** Checksums and parts of files that other threads are still working on. On a busy PC they take as long as they take. */
let threads = 0;
const counting = <T extends unknown[], R>(work: (...args: T) => Promise<R>) => async function counted(this: unknown, ...args: T): Promise<R> {
  threads += 1;
  try { return await work.apply(this, args); } finally { threads -= 1; }
};

/** Lets everything run that waits for nothing, after `ms` on the clock: until no thread works for it and for a while nothing has changed. */
export async function settle(ms = 0): Promise<void> {
  await vi.advanceTimersByTimeAsync(ms);
  for (let quiet = 0, seen: unknown = null; quiet < 12; quiet += 1) {
    await new Promise((done) => { really(done, 1); });
    await vi.advanceTimersByTimeAsync(0);
    const now = [queue.get(), pcs.mercy.asked.length, pcs.girni.asked.length, line.sent.length, line.open].map((one) => (typeof one === 'number' ? one : JSON.stringify(one))).join();
    if (now !== seen || threads) { quiet = 0; seen = now; }
  }
}

/** The clock stands until a test moves it, and the queue is empty before each. */
export function withQueue(): void {
  beforeEach(() => {
    threads = 0;
    const [digest, read] = [counting(crypto.subtle.digest), counting(Blob.prototype.arrayBuffer)];              // the real ones, taken before the spies stand there
    vi.spyOn(crypto.subtle, 'digest').mockImplementation(digest);
    vi.spyOn(Blob.prototype, 'arrayBuffer').mockImplementation(read);
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    Object.assign(pcs, twoPcs());
    replace([]);
  });
  afterEach(async () => {
    control.stop(ids());
    queue.get().batches.forEach(({ id }) => control.dropBatch(id));
    clearQueue();
    await settle(300);
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });
}

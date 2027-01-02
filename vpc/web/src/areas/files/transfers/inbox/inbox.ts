import type { Ref } from '../../types/files.ts';
import { findLink } from '../lib/core.ts';
import { pickedFiles } from '../lib/tree.ts';
import { send } from '../queue/control.ts';
import { onOver, queue } from '../queue/store.ts';
import { dropShared, keepTarget, sharedFiles, type Shared } from './db.ts';

type Target = { pc: string; dir: Ref };

// What has arrived, or what he has stopped, does not have to be kept any longer.
onOver(({ shared }) => { if (shared) void dropShared([shared]); });

const named = ({ file, name }: Shared): File => (file.name === name ? file : new File([file], name, { type: file.type, lastModified: file.lastModified }));

const claimed = new Set<string>();
/** Two windows of the app would else both send a file. The lock lasts as long as this window, so that the next one goes on with what it leaves behind. */
const claim = (id: string): Promise<boolean> => new Promise((say) => {
  if (claimed.has(id) || !navigator.locks) { say(true); return; }
  navigator.locks.request(`vpc-share:${id}`, { ifAvailable: true }, (lock) => {
    if (lock) claimed.add(id);
    say(Boolean(lock));
    return lock ? new Promise(() => {}) : undefined;
  }).catch(() => say(true));
});

/** Those that the queue does not hold yet. */
const starting = new Set<string>();
async function start(files: Shared[], to: Target, before?: (mine: Shared[]) => Promise<unknown>): Promise<void> {
  files.forEach(({ id }) => starting.add(id));
  const free = await Promise.all(files.map(({ id }) => claim(id)));
  const mine = files.filter((_, i) => free[i]);
  await before?.(mine).catch(() => {});
  if (mine.length) send(pickedFiles(mine.map(named)), to, mine.map(({ id }) => id));
  files.forEach(({ id }) => starting.delete(id));
}

/**
 * Shared files on their way. Where they go is noted first: from then on they go on by themselves, also after the app was closed. Where it cannot be noted they go
 * all the same, but not after a reload.
 */
export const sendShared = (files: Shared[], to: Target): Promise<void> => start(files, to, (mine) => keepTarget(mine, to));

/** After a start, and each time the strip comes anew: what had a target and is not on its way. */
export async function goOnShared(): Promise<void> {
  const kept = await sharedFiles();
  // Looked at after the wait: of two calls at once, each would else send the same file.
  const known = new Set(queue.get().items.map(({ shared }) => shared));
  const left = kept.filter(({ id, to }) => to && !known.has(id) && !starting.has(id) && findLink(to.pc));
  const goes = new Map<string, Shared[]>();
  for (const one of left) { const key = JSON.stringify(one.to); goes.set(key, [...goes.get(key) ?? [], one]); }
  await Promise.all([...goes.values()].map((files) => start(files, files[0].to!)));
}

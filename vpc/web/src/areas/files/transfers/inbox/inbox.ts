import type { Ref } from '../../types/files.ts';
import { findLink } from '../lib/core.ts';
import { pickedFiles } from '../lib/tree.ts';
import { send } from '../queue/control.ts';
import { onOver, queue } from '../queue/store.ts';
import { dropShared, keepTarget, sharedFiles, type Shared } from './db.ts';

// What has arrived, or what he has stopped, does not have to be kept any longer.
onOver(({ shared }) => { if (shared) void dropShared([shared]); });

const named = ({ file, name }: Shared): File => (file.name === name ? file : new File([file], name, { type: file.type, lastModified: file.lastModified }));

/** Shared files on their way. Where they go is noted first: from then on they go on by themselves, also after the app was closed. */
export async function sendShared(files: Shared[], to: { pc: string; dir: Ref }): Promise<void> {
  await keepTarget(files, to).catch(() => {});                              // without it they go all the same, but not after a reload
  send(pickedFiles(files.map(named)), to, files.map(({ id }) => id));
}

/** After a start: what had a target and has not come through. */
export async function goOnShared(): Promise<void> {
  const known = new Set(queue.get().items.map(({ shared }) => shared));
  const left = (await sharedFiles()).filter(({ id, to }) => to && !known.has(id) && findLink(to.pc));
  const goes = new Map<string, Shared[]>();
  for (const one of left) { const key = JSON.stringify(one.to); goes.set(key, [...goes.get(key) ?? [], one]); }
  for (const files of goes.values()) send(pickedFiles(files.map(named)), files[0].to!, files.map(({ id }) => id));
}

import { keyOf, second } from '../../lib/refs.ts';
import type { Ref } from '../../types/files.ts';
import { short } from '../lib/names.ts';
import type { Item, Policy } from '../types.ts';
import { getBatch, getItem, queue, setItem, underWay } from './store.ts';

/** "report.pdf", "report (2).pdf", "report (3).pdf" … never longer than the PC takes. */
export const nextName = (name: string): string => second(short(name, 247), Number(/ \((\d+)\)(\.[^.]*)?$/.exec(name)?.[1] ?? 1) + 1);

/** `name`, or the first of its numbered ones that `used` does not hold. */
export function freeName(name: string, used: ReadonlySet<string>): string {
  let free = name;
  while (used.has(free)) free = nextName(free);
  return free;
}

/**
 * The names that files of this page have on their way into a folder. Two of one name must not go there side by side (an iPhone calls every photo "image.jpg"): the
 * second would be asked about as "there already" and could replace the first, and its address deletes a part of the first that is not being written just then.
 */
export function namesIn(pc: string, root: boolean, dir: Ref, but?: number): Set<string> {
  const key = keyOf(dir);
  return new Set(queue.get().items.filter((item) => item.pc === pc && item.root === root && item.id !== but && underWay(item) && keyOf(item.dir) === key).map(({ name }) => name));
}

const sameAs = (dir: Ref, { name, size, lastModified }: File): string => JSON.stringify([keyOf(dir), name, size, lastModified]);
/** Says whether this very file is on its way into this folder since an earlier go: after a second tap or drop it would only arrive twice. */
export function onItsWay(pc: string, root: boolean): (dir: Ref, file: File) => boolean {
  const all = new Set(queue.get().items.filter((item) => item.pc === pc && item.root === root && underWay(item)).map(({ dir, file }) => sameAs(dir, file)));
  return (dir, file) => all.has(sameAs(dir, file));
}

const how: Record<Policy, (item: Item) => Partial<Item>> = {
  both: ({ id, pc, root, dir, name, was }) => ({ state: 'waits', name: freeName(nextName(name), namesIn(pc, root, dir, id)), was: was ?? name, address: undefined, sent: 0 }),
  replace: () => ({ state: 'waits', replace: true, address: undefined, sent: 0 }),
  skip: () => ({ state: 'stopped', error: '' }),
};
export const decide = (id: number, policy: Policy): void => setItem(id, how[policy](getItem(id)!));

/** There is something with that name. What he has said for all of them holds for this one too, else it waits for his word. */
export function taken(id: number): void {
  const policy = getBatch(getItem(id)!.batch)?.policy;
  if (policy && !(policy === 'replace' && getItem(id)!.replace)) decide(id, policy);
  else setItem(id, { state: 'taken' });
}

import { second } from '../../lib/refs.ts';
import type { Item, Policy } from '../types.ts';
import { getBatch, getItem, setItem } from './store.ts';

/** "report.pdf", "report (2).pdf", "report (3).pdf" … */
export const nextName = (name: string): string => second(name, Number(/ \((\d+)\)(\.[^.]*)?$/.exec(name)?.[1] ?? 1) + 1);

const how: Record<Policy, (item: Item) => Partial<Item>> = {
  both: ({ name, was }) => ({ state: 'waits', name: nextName(name), was: was ?? name, address: undefined, sent: 0 }),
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

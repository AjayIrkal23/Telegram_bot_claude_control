import { one } from '../../lib/refs.ts';
import { actOn, isLocked, passes, reasonOf } from '../lib/core.ts';
import type { Item } from '../types.ts';
import { Pauses, untilUnlocked } from './pause.ts';
import { getBatch, getItem, outlivesLock, queue, setQueue } from './store.ts';
import { taken } from './taken.ts';

/**
 * An address works for twelve hours, also after the idle lock (contracts 22.6), and asking for one does not put that lock off. So the page asks for those of all
 * files as soon as he has chosen them, and not when their turn comes: then a queue of hours goes on after the PC has locked itself. The PC keeps 8,192 for
 * everybody (`TOKENS` in `vpc/agent/transfer.py`). As root an address is good once, and vpc-root keeps 200 for everybody (`MAX` in `vpc/root/tickets.py`), so
 * fewer are asked for there.
 */
export const AHEAD = 3000;
export const ROOT_AHEAD = 150;
const SIDE_BY_SIDE = 8;

type Answer = { url: string; offset: number; id: string };
const asked = new Map<number, Promise<Answer>>();

/** The address of one file. Who asks while the question is under way gets the same answer: a second one would end the first address. */
export function addressOf(item: Item): Promise<Answer> {
  const now = asked.get(item.id);
  if (now) return now;
  const answer: Promise<Answer> = actOn(item.pc, item.root ? 'rfiles.upload' : 'files.upload', {
    ...one('dir', item.dir), name: item.name, size: item.size, mtime: item.mtime, overwrite: item.replace,
  }).finally(() => asked.delete(item.id));
  asked.set(item.id, answer);
  return answer;
}
export const known = ({ url, offset, id }: Answer): Partial<Item> => ({ address: url, row: id, sent: offset });

/** Files that a PC did not want. They say so when their turn comes. */
const refused = new Set<number>();
export const askAgain = (ids: number[]): void => ids.forEach((id) => refused.delete(id));

const wants = (item: Item, pc: string): boolean =>
  item.pc === pc && !item.address && (item.state === 'waits' || item.state === 'paused') && !refused.has(item.id) && getBatch(item.batch)?.state === 'open';

const asks = new Set<string>();
/** Asks for the addresses of all files that wait for this PC, in their order, until all have one or there are as many as the PC keeps. A PC that is locked is waited for. */
export async function askAhead(pc: string): Promise<void> {
  if (asks.has(pc)) return;
  asks.add(pc);
  const pauses = new Pauses();
  const next = (): Item[] => {
    const { items } = queue.get();
    const some = items.filter((item) => wants(item, pc));
    if (!some.length) return [];
    const held = (root: boolean) => items.filter((item) => item.pc === pc && item.root === root && outlivesLock(item)).length;
    let [user, root] = [AHEAD - held(false), ROOT_AHEAD - held(true)];
    return some.filter((item) => (item.root ? (root -= 1) : (user -= 1)) >= 0).slice(0, SIDE_BY_SIDE);
  };
  try {
    for (let some = next(); some.length; some = next()) {
      const answers = await Promise.allSettled(some.map(addressOf));
      const good = new Map<number, Answer>();
      let [locked, broken] = [false, false];
      answers.forEach((answer, i) => {
        const { id } = some[i];
        if (answer.status === 'fulfilled') good.set(id, answer.value);
        else if (isLocked(answer.reason)) locked = true;
        else if (passes(answer.reason)) broken = true;
        else if (reasonOf(answer.reason) === 'exists' && getItem(id)?.state === 'waits') taken(id);
        else refused.add(id);
      });
      // All of them in one step: with thousands of files each change of the queue is work for the page.
      if (good.size) setQueue(({ items }) => ({ items: items.map((item) => (good.has(item.id) && wants(item, pc) ? { ...item, ...known(good.get(item.id)!), start: good.get(item.id)!.offset } : item)) }));
      if (locked) await untilUnlocked(pc, () => !next().length);
      else if (broken) await pauses.wait();
      else pauses.reset();
    }
  } finally { asks.delete(pc); }
}

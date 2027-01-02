import { findLink, isLocked, looksAtScreen, passes, reasonOf, VpcError } from '../lib/core.ts';
import { sumOf } from '../lib/sum.ts';
import type { Item } from '../types.ts';
import { addressOf, askAhead, known } from './ahead.ts';
import { Pauses, untilUnlocked } from './pause.ts';
import { cutRequest, LineBroke, Over, put, type Came } from './put.ts';
import { getBatch, getItem, outlivesLock, queue, setItem, setSent } from './store.ts';
import { taken } from './taken.ts';

/** Up to here a file is counted before it leaves: then one request does it all. */
const SMALL = 32 << 20;
const AT_ONCE = 2;

const running = new Map<number, AbortController>();
const onPc = (pc: string): number => [...running.keys()].filter((id) => getItem(id)?.pc === pc).length;

/** Starts what may start: two at once for each PC, in their order; one while he looks at the live screen, which needs the line more. The others get their addresses. */
export function work(pc: string): void {
  begin(pc);
  void askAhead(pc);
}
function begin(pc: string): void {
  while (onPc(pc) < (looksAtScreen() ? 1 : AT_ONCE)) {
    const mine = queue.get().items.filter((item) => item.pc === pc);
    const waits = mine.filter((item) => item.state === 'waits' && !running.has(item.id) && getBatch(item.batch)?.state === 'open');
    // While the PC is locked only those go on that have their address. The others hold up none of them.
    const locked = !findLink(pc)?.get().unlocked;
    const next = locked ? waits.find(outlivesLock) : waits[0];
    if (!next) {
      if (waits.length && !onPc(pc) && !mine.some(({ state }) => state === 'locked')) setItem(waits[0].id, { state: 'locked' });         // nothing moves any more: one says why
      if (waits.length) void afterUnlock(pc);
      return;
    }
    const cut = new AbortController();
    running.set(next.id, cut);
    void deliver(next.id, cut.signal).finally(() => { running.delete(next.id); work(pc); });
  }
}

const unlocks = new Set<string>();
/** Goes on with all that waits for the PIN of this PC. */
async function afterUnlock(pc: string): Promise<void> {
  if (unlocks.has(pc)) return;
  unlocks.add(pc);
  const waits = () => queue.get().items.filter((item) => item.pc === pc && (item.state === 'locked' || item.state === 'waits'));
  await untilUnlocked(pc, () => !waits().length);
  unlocks.delete(pc);
  waits().filter(({ state }) => state === 'locked').forEach(({ id }) => setItem(id, { state: 'waits' }));
  work(pc);
}

/** Ends the request of a file; what has come stays on the PC. Whoever calls it says before what the file is now. */
export function cutItem(id: number): void {
  running.get(id)?.abort();
  cutRequest(id);
}

/** A file is counted once, however often its line breaks or he pauses it. */
const counted = new WeakMap<File, string>();
async function count(file: File, signal: AbortSignal): Promise<string> {
  const sum = counted.get(file) ?? await sumOf(file, signal);
  counted.set(file, sum);
  return sum;
}

const readable = (file: File): Promise<boolean> => file.slice(0, 1).arrayBuffer().then(() => true, () => false);
const GONE = 'This file cannot be read any more. Choose it again.';

/** Asks where to go on, sends the rest, and does that again until the file is whole on the PC or somebody has to decide. */
async function deliver(id: number, signal: AbortSignal): Promise<void> {
  const pauses = new Pauses();
  let [sum, damaged, renewed]: [Promise<string> | null, boolean, boolean] = [null, false, false];
  // A line that breaks often, but carries something each time, needs no long pause.
  const moves = (sent: number) => { pauses.reset(); setSent(id, sent); };
  const over = () => signal.aborted || !getItem(id);
  while (!over()) {
    const now = getItem(id)!;
    // One that waits for the line says so until the PC has answered: each try would make it flicker.
    if (now.state === 'waits') setItem(id, { state: 'runs', error: '' });
    try {
      sum ??= count(now.file, signal);
      sum.catch(() => {});                                                  // looked at where it is waited for
      const start = await where(now);                                       // first, while the PC is unlocked
      const early = now.root || now.size <= SMALL ? await sum : 'later';
      if (over()) return;
      setItem(id, { state: 'runs', sent: start });
      let came: Came = { offset: start };
      if (start < now.size || early !== 'later') came = await send(now, start, early, moves);
      if (!came.saved && came.offset === now.size) {
        setItem(id, { state: 'checks', sent: now.size });
        if (now.root) await where(getItem(id)!);                            // as root an address is good once
        came = await send(now, now.size, await sum, moves);
      }
      if (over()) return;
      if (came.saved) { done(id, came); return; }
      if (came.offset > start) continue;
    } catch (error) {
      if (over()) return;
      const reason = reasonOf(error);
      if (error instanceof Over) setItem(id, { address: undefined });
      else if (reason === 'sum' && !damaged) {
        // It was thrown away there. As root, with another time it is another file, which begins anew whatever is left.
        damaged = true;
        sum = null;
        counted.delete(now.file);
        setItem(id, { sent: 0, ...(now.root ? { mtime: now.mtime + 1 } : {}) });
      } else if (reason === 'exists') {
        taken(id);
        if (getItem(id)?.state === 'waits') continue;
        return;
      } else if (isLocked(error)) {
        setItem(id, { state: 'locked' });
        void afterUnlock(now.pc);
        return;
      } else if (now.root && reason === 'not_found' && !renewed) {
        renewed = true;                                                     // vpc-root keeps few addresses and had let this one go
        setItem(id, { address: undefined });
      } else if (error instanceof VpcError && !passes(error)) {
        failed(id, reason, error.msg);
        return;
      } else if (!(error instanceof VpcError || error instanceof LineBroke) || !await readable(now.file)) {
        // A file that was changed or taken away looks like a broken line, and would be tried for ever.
        setItem(id, { state: 'failed', error: GONE });
        return;
      }
    }
    if (over()) return;
    setItem(id, { state: 'again' });
    await pauses.wait();
  }
}

/** Plain bytes: a `File` would send its type along, which the PC does not ask for. */
const send = ({ id, pc, file }: Item, offset: number, sum: string, tell: (sent: number) => void): Promise<Came> =>
  put(id, pc, getItem(id)!.address!, { body: file.slice(offset), offset, sum }, tell);

/**
 * How much of it is there. An address that nothing has used yet knows it already; one of his own files says it by itself, also while the PC is locked. As root an
 * address is good once, so there, and without one or when it is over, the PC gives a new one.
 */
async function where(item: Item): Promise<number> {
  if (item.address && item.start !== undefined) { setItem(item.id, { start: undefined }); return item.start; }
  if (item.address && !item.root) {
    try { return (await put(item.id, item.pc, item.address, { body: null, offset: 0, sum: 'later' }, () => {})).offset; } catch (error) {
      if (!(error instanceof Over)) throw error;
    }
  }
  const answer = await addressOf(item);
  setItem(item.id, { ...known(answer), start: undefined });
  return answer.offset;
}

const done = (id: number, { checked }: Came): void => setItem(id, { state: 'done', sent: getItem(id)!.size, checked, address: undefined });

function failed(id: number, reason: string, msg: string): void {
  const { pc, root } = getItem(id)!;
  const error = msg || `${pc} could not save it.`;
  setItem(id, { state: 'failed', error });
  if (reason !== 'full') return;
  // None of the others would fit either. They say so at once, and "Try all again" takes them together.
  queue.get().items.filter((item) => item.pc === pc && item.root === root && item.state === 'waits' && !running.has(item.id))
    .forEach((item) => setItem(item.id, { state: 'failed', error }));
}

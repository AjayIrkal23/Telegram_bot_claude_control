import { findLink, isLocked, onVisible, passes } from '../lib/core.ts';

const FIRST = 1000;
const LONGEST = 30_000;
const wakers = new Set<() => void>();

/** At once instead of after the pause: the line is back, he is, or a PC is unlocked. */
export const wake = (): void => { [...wakers].forEach((go) => go()); };
window.addEventListener('online', wake);
onVisible((visible) => { if (visible) wake(); });

const pause = (ms: number): Promise<void> => new Promise((done) => {
  const go = () => { clearTimeout(timer); wakers.delete(go); done(); };
  const timer = window.setTimeout(go, ms);
  wakers.add(go);
});

/** Pauses that get longer, until something came through. */
export class Pauses {
  #next = FIRST;
  reset(): void { this.#next = FIRST; }
  async wait(): Promise<void> {
    const ms = this.#next;
    this.#next = Math.min(ms * 2, LONGEST);
    await pause(ms);
  }
}

/** Until this PC is unlocked, or `over` says that nobody waits any more. */
export async function untilUnlocked(pc: string, over: () => boolean): Promise<void> {
  const link = findLink(pc);
  const end = link?.subscribe(() => { if (link.get().unlocked) wake(); });
  try {
    while (!over() && !link?.get().unlocked) await pause(LONGEST);
  } finally { end?.(); }
}

/** Asks until there is an answer: a line that broke and a PC that is locked are over some time. What the PC refuses is thrown. `null`: `over` ended it. */
export async function insist<T>(pc: string, ask: () => Promise<T>, over: () => boolean, tell: (why: 'again' | 'locked' | null) => void): Promise<T | null> {
  const pauses = new Pauses();
  while (!over()) {
    try {
      const answer = await ask();
      tell(null);
      return answer;
    } catch (error) {
      if (isLocked(error)) { tell('locked'); await untilUnlocked(pc, over); } else if (passes(error)) { tell('again'); await pauses.wait(); } else throw error;
    }
  }
  return null;
}

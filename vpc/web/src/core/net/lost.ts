/**
 * An answer that got lost (contracts 5.4): after the next login the PC is asked what became of the tap. It is never sent
 * again by itself: only he knows whether it should still happen.
 */
import type { Pc } from '../types/pc.ts';
import { asVpcError, VpcError } from './error.ts';
import type { Talk } from './talk.ts';

const WAIT_MS = 60_000;          // for the next connection, and for what still runs there
const AGAIN_MS = 2000;

const sleep = (ms: number) => new Promise<void>((done) => window.setTimeout(done, ms));

/** `tapped`: the moment of the tap by this clock; `next`: the next session with that PC. */
export async function becameOf(pc: Pc, rid: string, tapped: number, broken: VpcError, next: () => Promise<Talk>): Promise<any> {
  const until = Date.now() + WAIT_MS;
  const session = () => Promise.race([next(), sleep(until - Date.now()).then(() => Promise.reject(broken))]);
  let talk = await session();
  for (;;) {
    const age = Math.round((Date.now() - tapped) / 1000);
    try {
      return await talk.became(rid, age);
    } catch (error) {
      const known = asVpcError(error);
      if (known.code === 'offline') { talk = await session(); continue; }
      if (known.code === 'busy' && Date.now() < until) { await sleep(AGAIN_MS); continue; }
      if (known.code !== 'not_found') throw known;
      // Only when the PC remembers further back than the tap is it sure that nothing arrived.
      throw age < Number(known.extra.kept_s) - 5
        ? new VpcError('not_done', 'This was not done.')
        : new VpcError('unknown_end', `${pc.name} no longer knows. Look whether it was done.`);
    }
  }
}

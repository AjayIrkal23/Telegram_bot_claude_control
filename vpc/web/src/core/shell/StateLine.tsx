import { runAct } from '../act/runAct.tsx';
import { formatDuration } from '../lib/format.ts';
import { awayText } from '../pages/Away.tsx';
import { findLink, getLinks } from '../state/app.ts';
import { useAllStates, useNow } from '../state/hooks.ts';
import { toast } from '../state/overlays.ts';
import type { LinkState } from '../types/link.ts';
import type { Pc, PcName } from '../types/pc.ts';
import { newBuild } from './newBuild.ts';
import css from './stateLine.module.css';

/** How the way to a PC is: "studio, 38 ms". */
function wayText(name: PcName, state: LinkState, fresh: boolean): string {
  if (state.state === 'connecting') return `${name} is connecting`;
  if (state.state === 'unpaired') return `${name} is not connected`;
  if (state.state === 'offline') return awayText(name, state, fresh);
  return state.rtt === null ? name : `${name}, ${state.rtt} ms`;
}

type Lock = { pcs: PcName[]; says: string; open: boolean };

/** How long the PCs stay unlocked. They decide: when the time shown is over and one says nothing, only that it is open. What all of them say is said once. */
export function locksOf(pcs: { name: PcName; state: LinkState }[], nowMs: number): Lock[] {
  const known = pcs.filter(({ state: { state } }) => state === 'ready' || state === 'locked');
  const left = known.map(({ state: { unlocked, unlockedUntil } }) => {
    const seconds = unlocked ? (unlockedUntil ?? 0) - nowMs / 1000 : 0;
    return seconds > 0 ? `in ${formatDuration(Math.max(60, seconds))}` : null;
  });
  if (left[0] && known.length === pcs.length && left.every((one) => one === left[0])) return [{ pcs: known.map(({ name }) => name), says: `Locks ${left[0]}`, open: true }];
  return known.map(({ name, state: { unlocked } }, i) => ({ pcs: [name], says: left[i] ? `${name} locks ${left[i]}` : `${name} is ${unlocked ? 'unlocked' : 'locked'}`, open: unlocked }));
}

/** Each says itself what went wrong. Of several, one line names those that are locked: each one's "Locked." would take the place of the other's. */
async function lockNow(pcs: PcName[]): Promise<void> {
  const ownEnd = pcs.length > 1;
  const done = (await Promise.all(pcs.map((name) => runAct(findLink(name)!, 'auth.lock', {}, { ownEnd }).then(() => name, () => null)))).filter(Boolean);
  if (ownEnd && done.length) toast(`${done.join(' and ')} ${done.length > 1 ? 'are' : 'is'} locked.`);
}

/** On computers, below every page: the way to the PCs, and how long they stay unlocked. The time is also the button that locks at once. */
export function StateLine({ pc }: { pc: Pc | null }) {
  const states = useAllStates();
  const shown = (pc && findLink(pc.name) ? [pc] : getLinks().map((link) => link.pc)).map(({ name }) => ({ name, state: states.get(name)! }));
  const now = useNow(shown.some(({ state }) => state.unlocked), 15_000);
  const fresh = Boolean(newBuild.use());
  return (
    <footer className={css.line}>
      {shown.map(({ name, state }) => <span key={name}>{wayText(name, state, fresh)}</span>)}
      <span className={css.gap} />
      {locksOf(shown, now).map(({ pcs, says, open }) => {
        if (!open) return <span key={says}>{says}</span>;
        const does = `Lock ${pcs.join(' and ')} now`;
        const lock = () => { void lockNow(pcs); };
        return <button key={pcs.join()} type="button" aria-label={`${says}. ${does}`} title={does} onClick={lock}>{says}</button>;
      })}
    </footer>
  );
}

import { formatClock, formatTime } from '../lib/format.ts';
import { asVpcError, cancelled } from '../net/error.ts';
import type { Link } from '../types/link.ts';
import type { LiveChange } from '../types/wire.ts';
import { runAct } from './runAct.tsx';
import { requestUnlock } from './unlock.tsx';

const READY_MS = 8000;

/** Resolves when the link answers again, or after a while anyway. */
function ready(link: Link): Promise<void> {
  return new Promise((resolve) => {
    const timer = window.setTimeout(end, READY_MS);
    const stop = link.subscribe(() => { if (link.get().state === 'ready') end(); });
    function end() { clearTimeout(timer); stop(); resolve(); }
  });
}

/** Says it to the PC; one that has locked itself is unlocked first. `cancelled` when he closes that sheet. */
async function say(link: Link, act: string, args: object): Promise<unknown> {
  const once = () => runAct(link, act, args, { quiet: true });
  try {
    return await once();
  } catch (error) {
    if (asVpcError(error).code !== 'locked') throw error;
    if (!await requestUnlock(link)) throw cancelled();
    return once();
  }
}

/** Keep. A change of the network counts only over a new socket: refused, a newer one is opened and it is said once more. */
export async function keep(link: Link, change: LiveChange): Promise<void> {
  if (!change.keep_act) return;
  const again = () => say(link, change.keep_act!, { id: change.id });
  try {
    await again();
  } catch (error) {
    const known = asVpcError(error);
    if (!change.net || known.code === 'not_found' || known.code === 'cancelled') throw known;
    const back = ready(link);
    link.reopen();
    await back;
    await again();
  }
}

/** Go back now, or Cancel for a planned restart. */
export function undo(link: Link, change: LiveChange): Promise<unknown> {
  const act = change.undo_act ?? (change.keep_act === 'change.keep' ? 'change.undo' : 'change.undo_root');
  return say(link, act, act.startsWith('change.') ? { id: change.id } : {});
}

/** What the bar says. Seconds run on from the PC's last number, also while the connection is away. */
export function changeText(change: LiveChange, pc: string, connected: boolean, now: number): string {
  const left = Math.max(0, Math.ceil((change.endsAt - now) / 1000));
  if (change.kind === 'timed') {
    return change.state === 'applying' ? `Applying on ${pc}: ${change.what}` : `${pc} is offline on purpose, back in ${formatClock(left)}`;
  }
  if (change.kind === 'count') {
    const off = /\boff\b/i.test(change.what);
    if (left > 60) return `${pc} ${off ? 'switches off' : 'restarts'} at ${formatTime(change.endsAt / 1000)}`;
    return `${off ? `Switching ${pc} off` : `Restarting ${pc}`} in ${left} s`;
  }
  if (change.state === 'applying') return `Applying on ${pc}: ${change.what}`;
  if (!connected) return `Reconnecting to ${pc}. Goes back in ${left} s`;
  return `${change.what}. Goes back in ${left} s`;
}

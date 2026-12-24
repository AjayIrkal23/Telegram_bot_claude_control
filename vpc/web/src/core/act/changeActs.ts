import { formatClock, formatTime } from '../lib/format.ts';
import { asVpcError } from '../net/error.ts';
import type { Link } from '../types/link.ts';
import type { LiveChange } from '../types/wire.ts';
import { runAct } from './runAct.tsx';

const READY_MS = 8000;

/** Resolves when the link answers again, or after a while anyway. */
function ready(link: Link): Promise<void> {
  return new Promise((resolve) => {
    const timer = window.setTimeout(end, READY_MS);
    const stop = link.subscribe(() => { if (link.get().state === 'ready') end(); });
    function end() { clearTimeout(timer); stop(); resolve(); }
  });
}

/** Keep. A change of the network counts only over a new socket: refused, a newer one is opened and it is said once more. */
export async function keep(link: Link, change: LiveChange): Promise<void> {
  if (!change.keep_act) return;
  const say = (quiet = true) => runAct(link, change.keep_act!, { id: change.id }, { quiet });
  try {
    await say();
  } catch (error) {
    const known = asVpcError(error);
    if (known.code === 'locked') { await say(false); return; }       // this one opens the unlock sheet
    if (!change.net || known.code === 'not_found') throw known;
    const back = ready(link);
    link.reopen();
    await back;
    await say();
  }
}

/** Go back now, or Cancel for a planned restart. */
export function undo(link: Link, change: LiveChange): Promise<unknown> {
  const act = change.undo_act ?? (change.keep_act === 'change.keep' ? 'change.undo' : 'change.undo_root');
  return runAct(link, act, act.startsWith('change.') ? { id: change.id } : {}, { quiet: true });
}

/** What the bar says. Seconds run on from the PC's last number, also while the connection is away. */
export function changeText(change: LiveChange, pc: string, connected: boolean, now: number): string {
  const left = Math.max(0, Math.ceil((change.endsAt - now) / 1000));
  if (change.kind === 'timed') {
    return change.state === 'applying' ? `Applying: ${change.what}` : `${pc} is offline on purpose, back in ${formatClock(left)}`;
  }
  if (change.kind === 'count') {
    const off = /\boff\b/i.test(change.what);
    if (left > 60) return `${pc} ${off ? 'switches off' : 'restarts'} at ${formatTime(change.endsAt / 1000)}`;
    return `${off ? `Switching ${pc} off` : `Restarting ${pc}`} in ${left} s`;
  }
  if (change.state === 'applying') return `Applying: ${change.what}`;
  if (!connected) return `Reconnecting to ${pc}. Goes back in ${left} s`;
  return `${change.what}. Goes back in ${left} s`;
}

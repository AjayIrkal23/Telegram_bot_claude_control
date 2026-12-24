import { useEffect, type CSSProperties } from 'react';
import { Button } from '../kit/Button.tsx';
import { PcScope } from '../kit/PcBadge.tsx';
import { asVpcError } from '../net/error.ts';
import { getLinks } from '../state/app.ts';
import { holdPage } from '../state/hold.ts';
import { useAllStates, useNow } from '../state/hooks.ts';
import { usePath } from '../state/nav.ts';
import { toast } from '../state/overlays.ts';
import type { Link } from '../types/link.ts';
import type { LiveChange } from '../types/wire.ts';
import css from './changeBar.module.css';
import { changeText, keep, undo } from './changeActs.ts';

const RANK = { timed: 0, count: 1, rev: 2 };
const REV_S = 60;

/** Every change with a way back, of every PC, above every page. */
export function ChangeBar() {
  const states = useAllStates();
  const onHome = usePath().length === 0;
  const all = getLinks().flatMap((link) => (states.get(link.pc.name)?.changes ?? []).map((change) => ({ link, change })))
    .filter(({ change }) => !(onHome && change.kind === 'timed'))          // the column of that PC says it already
    // What needs an answer, then what is over first, stands last: next to the thumb.
    .sort((a, b) => RANK[a.change.kind] - RANK[b.change.kind] || b.change.endsAt - a.change.endsAt);
  const waiting = all.length > 0;
  useEffect(() => (waiting ? holdPage() : undefined), [waiting]);
  if (!waiting) return null;
  return (
    <div className={css.bars} data-bars>
      {all.map(({ link, change }) => (
        <Waiting key={`${link.pc.name}${change.id}`} link={link} change={change} connected={['ready', 'locked'].includes(states.get(link.pc.name)?.state ?? '')} />
      ))}
    </div>
  );
}

function Waiting({ link, change, connected }: { link: Link; change: LiveChange; connected: boolean }) {
  const { pc } = link;
  const now = useNow();
  const left = Math.max(0, (change.endsAt - now) / 1000);
  const whole = change.kind === 'rev' ? REV_S : change.seconds_left;
  const run = (work: Promise<unknown>) => work.catch((error) => toast(asVpcError(error).msg || 'That did not work.', 'warn', pc.name));
  const pending = change.state === 'pending';
  const asks = connected && pending && change.kind === 'rev';
  return (
    <PcScope pc={pc} className={css.bar}>
      <p>
        <b role="status">{asks ? `${change.what} on ${pc.name}` : changeText(change, pc.name, connected, now)}</b>
        {asks && <span aria-label={`Goes back in ${Math.ceil(left)} seconds`}>{Math.ceil(left)} s</span>}
      </p>
      {pending && <span className={css.left} aria-hidden="true"><i style={{ '--left': `${Math.min(100, (100 * left) / Math.max(1, whole))}%` } as CSSProperties} /></span>}
      {asks && (
        <div className={css.buttons}>
          <Button onClick={() => run(undo(link, change))}>Go back</Button>
          <Button kind="primary" onClick={() => run(keep(link, change))}>Keep on {pc.name}</Button>
        </div>
      )}
      {connected && change.kind === 'count' && <div className={css.buttons}><Button onClick={() => run(undo(link, change))}>Cancel</Button></div>}
    </PcScope>
  );
}

import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Button } from '../kit/Button.tsx';
import { PcScope } from '../kit/PcBadge.tsx';
import { useTopDialog } from '../kit/topDialog.ts';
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

/** Every change with a way back, of every PC, above every page and every sheet. */
export function ChangeBar() {
  const states = useAllStates();
  const onHome = usePath().length === 0;
  const all = getLinks().flatMap((link) => (states.get(link.pc.name)?.changes ?? []).map((change) => ({ link, change })))
    .filter(({ change }) => !(onHome && change.kind === 'timed'))          // the column of that PC says it already
    // What needs an answer, then what is over first, stands last: next to the thumb.
    .sort((a, b) => RANK[a.change.kind] - RANK[b.change.kind] || b.change.endsAt - a.change.endsAt);
  const waiting = all.length > 0;
  useEffect(() => (waiting ? holdPage() : undefined), [waiting]);
  const top = useTopDialog(waiting);
  const [tall, setTall] = useState(0);
  if (!waiting) return null;
  const bars = all.map(({ link, change }) => (
    <Waiting key={`${link.pc.name}${change.id}`} link={link} change={change} connected={['ready', 'locked'].includes(states.get(link.pc.name)?.state ?? '')} />
  ));
  if (!top) return <div className={css.bars} data-bars>{bars}</div>;
  return (
    <>
      <div data-bars style={{ height: tall }} />                      {/* its place in the page, which does not jump under the sheet */}
      {createPortal(<Above dialog={top} onTall={setTall}>{bars}</Above>, top)}
    </>
  );
}

/** A sheet is open: the bar stands inside its dialog, or nothing of it could be pressed, and the sheet ends above it (`--bars`). */
function Above({ dialog, onTall, children }: { dialog: HTMLDialogElement; onTall: (px: number) => void; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const element = box.current!;
    const measure = () => {
      dialog.style.setProperty('--bars', `${element.offsetHeight}px`);
      onTall(element.offsetHeight);
    };
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(element, { box: 'border-box' });
    return () => { watch.disconnect(); dialog.style.removeProperty('--bars'); };
  }, [dialog, onTall]);
  return <div className={css.above}><div ref={box} className={css.bars}>{children}</div></div>;
}

function Waiting({ link, change, connected }: { link: Link; change: LiveChange; connected: boolean }) {
  const { pc } = link;
  const now = useNow();
  const left = Math.max(0, (change.endsAt - now) / 1000);
  const whole = change.kind === 'rev' ? REV_S : change.seconds_left;
  const run = (work: Promise<unknown>) => work.catch((error) => {
    const { code, msg } = asVpcError(error);
    if (code !== 'cancelled') toast(msg || 'That did not work.', 'warn', pc.name);
  });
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

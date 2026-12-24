import { IconClockPause, IconRestore } from '@tabler/icons-react';
import { useEffect } from 'react';
import { Button } from '../kit/Button.tsx';
import { PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { asVpcError } from '../net/error.ts';
import { getLinks } from '../state/app.ts';
import { holdPage } from '../state/hold.ts';
import { useAllStates, useNow } from '../state/hooks.ts';
import { usePath } from '../state/nav.ts';
import { toast } from '../state/overlays.ts';
import { useMainButton, type MainButton } from '../telegram/buttons.ts';
import type { Link } from '../types/link.ts';
import type { LiveChange } from '../types/wire.ts';
import css from './changeBar.module.css';
import { changeText, keep, undo } from './changeActs.ts';

const RANK = { timed: 0, count: 1, rev: 2 };

/** Every change with a way back, of every PC, on every page. The buttons are Telegram's own, or the bar of the shell. */
export function ChangeBar() {
  const states = useAllStates();
  const onHome = usePath().length === 0;
  const all = getLinks().flatMap((link) => (states.get(link.pc.name)?.changes ?? []).map((change) => ({ link, change })))
    .filter(({ change }) => !(onHome && change.kind === 'timed'))          // its card says it already
    // What needs an answer, then what is over first, stands last: next to the big buttons, which are about it.
    .sort((a, b) => RANK[a.change.kind] - RANK[b.change.kind] || b.change.endsAt - a.change.endsAt);
  const waiting = all.length > 0;
  useEffect(() => (waiting ? holdPage() : undefined), [waiting]);
  if (!waiting) return null;
  return (
    <div className={css.bars} data-bars>
      {all.map(({ link, change }, i) => (
        <Bar key={`${link.pc.name}${change.id}`} link={link} change={change} last={i === all.length - 1}
          connected={['ready', 'locked'].includes(states.get(link.pc.name)?.state ?? '')} />
      ))}
    </div>
  );
}

function Bar({ link, change, connected, last }: { link: Link; change: LiveChange; connected: boolean; last: boolean }) {
  const { pc } = link;
  const now = useNow();
  const left = Math.max(0, Math.ceil((change.endsAt - now) / 1000));
  const run = (work: Promise<unknown>) => work.catch((error) => toast(asVpcError(error).msg || 'That did not work.', 'warn', pc.name));
  const color = { fill: pc.line.fill, text: pc.line.on_fill };
  let button: MainButton | null = null;
  if (connected && change.kind === 'count') button = { text: 'Cancel', color, onClick: () => run(undo(link, change)) };
  else if (connected && change.kind === 'rev' && change.state === 'pending') {
    button = {
      text: `Keep on ${pc.name} · ${left} s`, color, onClick: () => run(keep(link, change)),
      secondary: { text: 'Go back now', onClick: () => run(undo(link, change)) },
    };
  }
  useMainButton(last ? button : null);
  const Icon = change.kind === 'rev' ? IconRestore : IconClockPause;
  return (
    <PcScope pc={pc} className={css.bar}>
      <PcBadge size={24} />
      <p role="status">{changeText(change, pc.name, connected, now)}</p>
      {!last && button ? <Button onClick={button.onClick}>{change.kind === 'rev' ? 'Keep' : button.text}</Button>
        : <Icon size={20} stroke={1.8} aria-hidden="true" />}
    </PcScope>
  );
}

import { IconDots, IconLock, IconPower, IconRotateClockwise } from '@tabler/icons-react';
import { useState } from 'react';
import { requestUnlock } from '../act/unlock.tsx';
import { useAct } from '../act/useAct.ts';
import { Button } from '../kit/Button.tsx';
import { Lamp, PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { QuickGrid } from '../kit/Quick.tsx';
import { Row } from '../kit/Rows.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { formatAgo } from '../lib/format.ts';
import { getAreas } from '../state/app.ts';
import { useLinkState, useNow, useTopicState } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { lockText } from '../shell/PcHeader.tsx';
import { tabsOf } from '../shell/tabs.tsx';
import { serves } from '../system.ts';
import type { Link } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import { AwayPart, NewPart } from './CardStates.tsx';
import css from './card.module.css';
import { Figures } from './Figures.tsx';
import { OwnPageNote } from './OwnPage.tsx';

const PLACES = new Set(['screen', 'terminal', 'files']);

/** One PC on Home: what it does now, its quick switches, and the way into it. */
export function PcCard({ link }: { link: Link }) {
  const { pc } = link;
  const state = useLinkState(pc.name);
  const now = useNow(state.state === 'offline' || state.unlocked, 15_000);
  const away = state.state === 'offline';
  return (
    <PcScope pc={pc} className={away ? `${css.card} ${css.away}` : css.card}>
      <button type="button" className={css.head} onClick={() => go(state.state === 'unpaired' ? [pc.name, 'connect'] : [pc.name, 'overview'])}>
        <PcBadge size={40} />
        <span className={css.names}>
          <span className={css.first}>
            <span className={css.name}>{pc.name}</span>
            {state.rtt !== null && !away && <span className={css.ms}>{state.rtt} ms</span>}
            <Lamp state={state.state} />
          </span>
          <span className={css.place}>
            <span>{pc.place}</span>{state.state !== 'unpaired' && <> · <span>{lockText(state, now)}</span></>}<Used shared={pc.shared} on={state.state === 'ready'} />
          </span>
        </span>
      </button>
      <Body link={link} />
    </PcScope>
  );
}

function Body({ link }: { link: Link }) {
  const state = useLinkState(link.pc.name);
  if (state.state === 'unpaired') return <NewPart link={link} />;
  if (state.state === 'locked') {
    return (
      <div className={css.locked}>
        <p>Nothing is shown before the unlock.</p>
        <Button kind="primary" wide icon={IconLock} onClick={() => { void requestUnlock(link); }}>Unlock {link.pc.name}</Button>
      </div>
    );
  }
  if (state.state === 'offline') return <AwayPart link={link} />;
  return (
    <>
      <Figures />
      <QuickGrid where="home" />
      <Places pc={link.pc} />
      <OwnPageNote link={link} />
    </>
  );
}

/** On a PC that others use: when somebody last touched it. */
function Used({ shared, on }: { shared: boolean; on: boolean }) {
  const { data } = useTopicState('sessions', {}, { pause: !shared || !on });
  if (!shared || !on || !data) return null;
  const idle = (data as { rows: { type: string; idle_s: number | null }[] }).rows.map(({ idle_s }) => idle_s).filter((s): s is number => s !== null);
  if (!idle.length) return null;
  const at = Date.now() / 1000 - Math.min(...idle);
  return <> · <span>used {formatAgo(at)}</span></>;
}

function Places({ pc }: { pc: Pc }) {
  const { name } = pc;
  const [more, setMore] = useState(false);
  const act = useAct(name);
  const state = useLinkState(name);
  const then = (work: () => unknown) => () => { setMore(false); return work(); };
  const claude = getAreas().find(({ id }) => id === 'claude' && serves(state, id));
  return (
    <div className={css.places}>
      {tabsOf(pc, state).filter(({ id }) => PLACES.has(id)).map(({ id, title, icon }) => <Button key={id} icon={icon} onClick={() => go([name, id])}>{title}</Button>)}
      <Button icon={IconDots} label={`More for ${name}`} onClick={() => setMore(true)} />
      <Sheet open={more} onClose={() => setMore(false)} title="More" pc={name}>
        <div className={css.more}>
          {claude && <Row icon={claude.icon} title="Claude" onClick={then(() => go([name, 'settings', claude.id]))} />}
          {state.actions.has('power.reboot') && <Row icon={IconRotateClockwise} title="Restart" onClick={then(() => act('power.reboot', { delay_min: 0 }))} />}
          {state.actions.has('power.off') && <Row icon={IconPower} title="Switch off" danger onClick={then(() => act('power.off', { delay_min: 0 }))} />}
        </div>
      </Sheet>
    </div>
  );
}

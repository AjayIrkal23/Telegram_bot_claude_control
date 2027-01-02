import { IconDots } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { requestUnlock } from '../act/unlock.tsx';
import { useAct } from '../act/useAct.ts';
import { Button } from '../kit/Button.tsx';
import { PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { PcPicture } from '../kit/PcPicture.tsx';
import { Row } from '../kit/Rows.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { getAreas } from '../state/app.ts';
import { useLinkState, useTopicState } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { toast } from '../state/overlays.ts';
import { tabsOf } from '../shell/tabs.tsx';
import { serves } from '../system.ts';
import type { Facts } from '../types/home.ts';
import type { Link } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import { Away, State } from './Away.tsx';
import { Figures } from './Figures.tsx';
import css from './home.module.css';

/** One PC on Home: its picture, which leads to its screen, its name, and the way into it. With room also its figures. */
export function PcColumn({ link, facts, wide }: { link: Link; facts?: Facts; wide: boolean }) {
  const { pc } = link;
  const { state } = useLinkState(pc.name);
  const [open] = tabsOf(pc, useLinkState(pc.name)).filter(({ id }) => id === 'screen');
  const there = state === 'ready' || state === 'connecting';
  const { error } = useTopicState('live', undefined, { pc: pc.name });
  // Else its column of figures would be dashes, or missing from the table, without a word.
  const unread = state === 'ready' && error && error.code !== 'locked' && error.code !== 'offline';
  return (
    <PcScope pc={pc} className={css.pc}>
      {there && open
        ? <button type="button" className={css.picture} aria-label={`Screen of ${pc.name}`} onClick={() => go([pc.name, 'screen'])}><PcPicture pc={pc} /><span className={css.screen}>Screen</span></button>
        : <div className={css.picture}><PcPicture pc={pc} /></div>}
      <div className={css.who}>
        <button type="button" onClick={() => go([pc.name, state === 'unpaired' ? 'connect' : 'overview'])}>
          <Named pc={pc} wide={wide} />
        </button>
        {there && <More pc={pc} />}
      </div>
      <Ways link={link} wide={wide} />
      {/* Below the buttons, so the two PCs keep theirs on one line. */}
      {unread && <State says="Its figures cannot be read just now." />}
      {wide && facts && state !== 'unpaired' && state !== 'locked' && (facts.live || (state !== 'offline' && !unread)) && <Figures pc={pc} facts={facts} />}
    </PcScope>
  );
}

/** Sign, name and place. In the narrow column of a phone the place is as short as it can be: "Office server", without what follows the comma. */
export function Named({ pc, wide }: { pc: Pc; wide: boolean }) {
  const place = wide ? pc.place : pc.place.split(',')[0];
  return <><PcBadge pc={pc} size={wide ? 32 : 24} /><span><b>{pc.name}</b><small>{place.charAt(0).toUpperCase() + place.slice(1)}</small></span></>;
}

/** The way into the PC, or what stands in it. */
function Ways({ link, wide }: { link: Link; wide: boolean }) {
  const { pc } = link;
  const state = useLinkState(pc.name);
  if (state.state === 'unpaired') return <New link={link} />;
  if (state.state === 'offline') return <Away link={link} small />;
  if (state.state === 'locked') return <State says=""><Button kind="primary" onClick={() => { void requestUnlock(link); }}>Unlock {pc.name}</Button></State>;
  return (
    <div className={css.ways}>
      {tabsOf(pc, state).filter(({ id }) => id === 'terminal' || id === 'files' || (wide && id === 'settings'))
        .map(({ id, title }) => <Button key={id} onClick={() => go([pc.name, id])}>{title}</Button>)}
    </div>
  );
}

/** The PC does not know this device: connect it, or, when it does not answer at all, say so. */
function New({ link }: { link: Link }) {
  const { refusal } = useLinkState(link.pc.name);
  const [answers, setAnswers] = useState<boolean | null>(null);
  useEffect(() => {
    let mine = true;
    if (!refusal) void link.probe().then((found) => { if (mine) setAnswers(found); });
    return () => { mine = false; };
  }, [link, refusal]);
  const again = async () => {
    setAnswers(null);
    const found = await link.probe();
    setAnswers(found);
    if (!found) toast(`${link.pc.name} still does not answer.`, 'info', link.pc.name);
  };
  if (!refusal && answers === false) return <State says="Not set up yet, or off."><Button onClick={again}>Look again</Button></State>;
  // The words of the login PC, "… gives no pass for that PC", mean nothing on the card of the other one.
  const says = refusal?.code === 'not_shown' ? `${link.pc.name} does not show itself here yet. In the app inside Telegram: This app › Web login.`
    : refusal ? refusal.msg || `${link.pc.name} does not know this device.` : 'Not connected yet.';
  return (
    <State says={says}>
      <Button kind="primary" busy={!refusal && answers === null} onClick={() => go([link.pc.name, 'connect'])}>Connect {link.pc.name}</Button>
    </State>
  );
}

/** What he does with a PC as a whole. A row that asks says what the question says: it names the PC. */
function More({ pc }: { pc: Pc }) {
  const { name } = pc;
  const [more, setMore] = useState(false);
  const act = useAct(name);
  const state = useLinkState(name);
  const then = (work: () => unknown) => () => { setMore(false); return work(); };
  const claude = getAreas().find(({ id }) => id === 'claude' && serves(state, id));
  return (
    <>
      <Button kind="plain" icon={IconDots} label={`More for ${name}`} onClick={() => setMore(true)} />
      <Sheet open={more} onClose={() => setMore(false)} title={name} pc={name}>
        {claude && <Row title="Claude" onClick={then(() => go([name, 'settings', claude.id]))} />}
        {state.unlocked && <Row title={`Lock ${name}`} onClick={then(() => act('auth.lock'))} />}
        {state.actions.has('power.reboot') && <Row title={`Restart ${name}`} onClick={then(() => act('power.reboot', { delay_min: 0 }))} />}
        {state.actions.has('power.off') && <Row title={`Switch ${name} off`} danger onClick={then(() => act('power.off', { delay_min: 0 }))} />}
      </Sheet>
    </>
  );
}

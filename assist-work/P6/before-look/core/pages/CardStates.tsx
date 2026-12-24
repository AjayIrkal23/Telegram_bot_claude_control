import { IconBolt, IconLink } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { runAct } from '../act/runAct.tsx';
import { Button } from '../kit/Button.tsx';
import { formatClock } from '../lib/format.ts';
import { changeText } from '../act/changeActs.ts';
import { updateNow } from '../pwa/NewVersion.tsx';
import { getConfig, getLinks } from '../state/app.ts';
import { useAllStates, useLinkState, useNow } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { newBuild } from '../shell/newBuild.ts';
import { openOutside } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import css from './card.module.css';
import { Figures } from './Figures.tsx';

const WAKE_MS = 3 * 60_000;
const signalKey = (pc: string) => `vpc.signal.${pc}`;
/** When a signal was sent to this PC and nothing was heard of it since; kept over a reload. */
const signalSent = (pc: string, lastSeen: number | null): number => {
  try {
    const sent = Number(sessionStorage.getItem(signalKey(pc))) || 0;
    return sent > (lastSeen ?? 0) ? sent : 0;
  } catch {
    return 0;
  }
};
const keepSignal = (pc: string) => {
  try { sessionStorage.setItem(signalKey(pc), String(Date.now())); } catch { /* a page without storage forgets it at a reload */ }
};

/** The PC does not know this device: connect it, or, when it does not answer at all, say so. */
export function NewPart({ link }: { link: Link }) {
  const { refusal } = useLinkState(link.pc.name);
  const [answers, setAnswers] = useState<boolean | null>(null);
  useEffect(() => {
    let mine = true;
    if (!refusal) void link.probe().then((found) => { if (mine) setAnswers(found); });
    return () => { mine = false; };
  }, [link, refusal]);
  if (!refusal && answers === false) {
    return (
      <div className={css.note}>
        <p>Not set up yet, or off.</p>
        <Button onClick={() => { setAnswers(null); void link.probe().then(setAnswers); }}>Look again</Button>
      </div>
    );
  }
  return (
    <div className={css.locked}>
      {refusal && <p>{refusal.msg || `${link.pc.name} does not know this device.`}</p>}
      <Button kind="primary" wide icon={IconLink} busy={!refusal && answers === null} onClick={() => go([link.pc.name, 'connect'])}>Connect {link.pc.name}</Button>
    </div>
  );
}

/** Page and PC speak different versions (ui-shell.md 10.4). A PC's own page always fits it, so there is always a way in. */
function Outdated({ link: { pc }, behind }: { link: Link; behind: 'app' | 'pc' }) {
  const fresh = newBuild.use();
  if (fresh && behind === 'app') {
    return <div className={css.note}><p>This page is too old for {pc.name}.</p><Button kind="primary" onClick={updateNow}>Update now</Button></div>;
  }
  const [first, ...others] = getConfig().pcs.map(({ name }) => name);
  return (
    <div className={css.locked}>
      <p>{pc.name} and this page do not fit: one of the two is not updated.</p>
      {window.location.host !== pc.host && <Button kind="primary" onClick={() => openOutside(`https://${pc.host}/`)}>Open {pc.name}&apos;s page</Button>}
      <p>A Claude session on {first} updates {others.length > 1 ? 'all of them' : 'both'}: ./vpc/install.sh{others.map((name) => `, then ./vpc/install.sh ${name}`).join('')}.</p>
    </div>
  );
}

/** The PC does not answer: its last figures, and the way to switch it on where another PC can do that. */
export function AwayPart({ link }: { link: Link }) {
  const { pc } = link;
  const states = useAllStates();
  const own = states.get(pc.name)!;
  const [sent, setSent] = useState(() => signalSent(pc.name, own.lastSeen));
  const timed = own.changes.find(({ kind }) => kind === 'timed');
  const waiting = sent > 0 && Date.now() - sent < WAKE_MS;
  const now = useNow(waiting || Boolean(timed));
  const helper = getLinks().find((other) => {
    const { state, caps } = states.get(other.pc.name)!;
    return state === 'ready' && Array.isArray(caps.wake) && caps.wake.includes(pc.name);
  });
  const wake = async () => {
    if (!helper) return;
    await runAct(helper, 'power.wake', { name: pc.name });
    keepSignal(pc.name);
    setSent(Date.now());
  };
  if (own.outdated) return <Outdated link={link} behind={own.outdated} />;
  const says = timed ? changeText(timed, pc.name, false, now)
    : waiting ? `Signal sent, waiting for ${pc.name} · ${formatClock((sent + WAKE_MS - now) / 1000)}`
      : sent ? `${pc.name} has not answered. Somebody has to press its button.`
        : helper ? `${pc.name} does not answer.` : `${pc.name} cannot be started from here.`;
  return (
    <>
      <Figures />
      <div className={css.note}>
        <p>{says}</p>
        {helper && !waiting && !timed && <Button icon={IconBolt} onClick={wake}>{sent ? 'Send again' : 'Switch on'}</Button>}
      </div>
    </>
  );
}

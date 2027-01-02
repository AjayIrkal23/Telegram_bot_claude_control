import { useState, type ReactNode } from 'react';
import { changeText } from '../act/changeActs.ts';
import { runAct } from '../act/runAct.tsx';
import { Button } from '../kit/Button.tsx';
import { formatClock, formatWhen } from '../lib/format.ts';
import { updateNow } from '../pwa/NewVersion.tsx';
import { newBuild } from '../shell/newBuild.ts';
import { getLinks } from '../state/app.ts';
import { useAllStates, useNow } from '../state/hooks.ts';
import { toast } from '../state/overlays.ts';
import { openOutside } from '../telegram/telegram.ts';
import type { Link, LinkState } from '../types/link.ts';
import css from './away.module.css';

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

/** A try by his hand. When it changes nothing the page looks as before, so the answer is said. */
export async function tryNow(link: Link): Promise<void> {
  await link.retry();
  const { state, refusal } = link.get();
  if (state === 'offline') toast(`${link.pc.name} still does not answer.`, 'info', link.pc.name);
  else if (refusal) toast(`${link.pc.name} still says no.`, 'info', link.pc.name);
}

/** Why nothing comes from a PC, in one line: the foot of a computer says the same as its page. `fresh`: a newer page is there to load. */
export function awayText(name: string, { outdated, changes, lastSeen }: LinkState, fresh: boolean): string {
  if (outdated) return tooOld(outdated, fresh) ? `This page is too old for ${name}` : `${name} and this page do not fit`;
  if (changes.some(({ kind }) => kind === 'timed')) return `${name} is offline on purpose`;
  return lastSeen ? `${name} does not answer since ${formatWhen(lastSeen / 1000)}` : `${name} does not answer`;
}
const tooOld = (behind: 'app' | 'pc', fresh: boolean) => fresh && behind === 'app';

/** The PC does not answer: since when, and the way to switch it on where another PC can do that. `small`: in its column on Home, under its name. */
export function Away({ link, small }: { link: Link; small?: boolean }) {
  const { pc } = link;
  const states = useAllStates();
  const own = states.get(pc.name)!;
  const [sent, setSent] = useState(() => signalSent(pc.name, own.lastSeen));
  const timed = own.changes.find(({ kind }) => kind === 'timed');
  const waiting = sent > 0 && Date.now() - sent < WAKE_MS;
  const now = useNow(waiting || Boolean(timed));
  const helper = getLinks().find((other) => {
    const { state, caps } = states.get(other.pc.name)!;
    return (state === 'ready' || state === 'locked') && Array.isArray(caps.wake) && caps.wake.includes(pc.name);          // locked: the tap asks for its PIN
  });
  const wake = async () => {
    if (!helper) return;
    await runAct(helper, 'power.wake', { name: pc.name });
    keepSignal(pc.name);
    setSent(Date.now());
  };
  if (own.outdated) return <Outdated link={link} behind={own.outdated} />;
  const when = own.lastSeen && formatWhen(own.lastSeen / 1000);
  const seen = when ? `Last seen ${when.length > 5 ? '' : 'at '}${when}. ` : '';          // longer: the day stands before the time
  const says = timed ? changeText(timed, pc.name, false, now)
    : waiting ? `Signal sent, waiting for ${pc.name} · ${formatClock((sent + WAKE_MS - now) / 1000)}`
      : sent ? `${pc.name} has not answered. Somebody has to press its button.`
        : helper ? `${seen || (small ? 'Does not answer. ' : '')}Trying again.` : `${seen}${pc.name} cannot be started from here.`;
  return (
    <State title={small ? undefined : `${pc.name} does not answer`} says={says}>
      {helper && !waiting && !timed && <Button kind="primary" onClick={wake}>{sent ? 'Send again' : 'Switch on'}</Button>}
      {!timed && <Button onClick={() => tryNow(link)}>Try now</Button>}
    </State>
  );
}

/** Page and PC speak different versions (ui-shell.md 10.4). A PC's own page always fits it, so there is always a way in. */
function Outdated({ link: { pc }, behind }: { link: Link; behind: 'app' | 'pc' }) {
  const fresh = newBuild.use();
  if (tooOld(behind, Boolean(fresh))) return <State says={`This page is too old for ${pc.name}.`}><Button kind="primary" onClick={updateNow}>Update now</Button></State>;
  return (
    <State says={`${pc.name} and this page do not fit: one of the two is not updated. Update it: Your PCs › ${pc.name} › Download the installer.`}>
      {window.location.host !== pc.host && <Button kind="primary" onClick={() => openOutside(`https://${pc.host}/`)}>Open {pc.name}&apos;s page</Button>}
    </State>
  );
}

/** What is with a PC, and what he can do about it. */
export function State({ title, says, children }: { title?: string; says: string; children?: ReactNode }) {
  return (
    <div className={css.state}>
      {title && <h1>{title}</h1>}
      <p>{says}</p>
      <div className={css.buttons}>{children}</div>
    </div>
  );
}

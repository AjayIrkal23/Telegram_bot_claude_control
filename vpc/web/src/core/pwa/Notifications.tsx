import { IconBell, IconBellOff, IconSend } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { requestUnlock } from '../act/unlock.tsx';
import { Button } from '../kit/Button.tsx';
import { Row, Section, Toggle } from '../kit/Rows.tsx';
import { APP_NAME } from '../name.ts';
import { canInstall, installWay } from '../shell/install.ts';
import { getConfig, getLinks } from '../state/app.ts';
import { useAllStates } from '../state/hooks.ts';
import { toast } from '../state/overlays.ts';
import { isPhone } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import { InBrowser } from './Install.tsx';
import { askBrowser, choose, pushes, pushWay, renewPush, sendTest, switchOff, switchOn, type PushChoice } from './push.ts';
import css from './pwa.module.css';
import { QuietHours } from './QuietHours.tsx';

/** What he holds. A tablet is a phone in everything else; an iPad may call itself a Mac, and a tablet with Android is not "Mobile". */
const device = (agent = navigator.userAgent) => (!isPhone ? 'computer' : /iPad|Macintosh/.test(agent) || (/Android/.test(agent) && !/Mobile/.test(agent)) ? 'tablet' : 'phone');

/** Notifications on the device in his hand (ui-shell.md 10.5): a switch for each PC, and under it what that one tells. */
export function Notifications() {
  pushes.use();                                             // also when the browser has just said yes or no
  const states = useAllStates();
  const connected = getLinks().filter(({ pc: { name } }) => ['ready', 'locked'].includes(states.get(name)!.state));
  const links = connected.filter(({ pc: { name } }) => states.get(name)!.actions.has('push.get'));   // a PC of another system may have none
  const way = pushWay();
  const title = `Notifications on this ${device()}`;
  if (way === 'telegram') return <InTelegram title={title} />;
  if (connected.some((link) => states.get(link.pc.name)!.guest) || (connected.length && !links.length)) return null;
  if (way === 'install') {
    // Inside another app's browser the steps do not stand above: that row sends him to Safari.
    const next = installWay(canInstall.get()) === 'ios' ? 'The three steps stand above.' : `Open ${window.location.host} in Safari first.`;
    return <Section title={title}><Row icon={IconBellOff} title="Install the app first" note={`An iPhone or iPad gives notifications to installed apps only. ${next}`} /></Section>;
  }
  if (way === 'none') {
    return <Section title={title}><Row icon={IconBellOff} title="This browser has none" note={`Open ${window.location.host} in ${isPhone ? 'Chrome' : 'Chrome, Edge or Firefox'} and switch them on there.`} /></Section>;
  }
  if (way === 'blocked') {
    return <Section title={title}><Row icon={IconBellOff} title="Notifications are blocked for this page" note={`Allow them in the settings of the browser or the ${device()}, then come back here.`} /></Section>;
  }
  return (
    <>
      <Section title={title} note={isPhone
        ? `While your ${device()} gets them, the chat gets the same messages without a sound. Lock everything also ends them, until you unlock this app again.`
        : 'On a computer they come only while the browser runs. Lock everything also ends them, until you unlock this app again.'}>
        {links.map((link) => <OnePc key={link.pc.name} link={link} unlocked={states.get(link.pc.name)!.unlocked} />)}
        {!links.length && <Row title="No PC answers just now" note="Their switches are back when one does." />}
      </Section>
      {links.filter((link) => states.get(link.pc.name)!.unlocked).map((link) => <What key={link.pc.name} link={link} />)}
    </>
  );
}

const InTelegram = ({ title }: { title: string }) => (
  <Section title={title}>
    <InBrowser icon={IconBell} title="Only the app of its own has them" note="Here the chat tells you when somebody wants in or a change went back. Jobs, disks and a PC that does not answer are told only by the app of its own." />
  </Section>
);

function OnePc({ link, unlocked }: { link: Link; unlocked: boolean }) {
  const { name } = link.pc;
  const { choice, again } = pushes.use()[name] ?? { choice: null, again: false };
  const [asking, setAsking] = useState(true);               // until the PC has answered nobody knows whether it is on
  useEffect(() => { if (unlocked) void renewPush(link).finally(() => setAsking(false)); }, [link, unlocked]);
  if (!unlocked) return <Row title={name} note={`Unlock ${name} to see and change it`} onClick={() => requestUnlock(link)} />;
  const on = Boolean(choice?.sub) && !again;
  const change = async (next: boolean) => {
    if (!next) await switchOff(link);
    else if (await askBrowser()) await switchOn(link);
    // A no has a row of its own; a question that was only closed would leave the switch off without a word.
    else if (Notification.permission === 'default') toast('Not switched on: the browser’s question was closed without an answer.', 'warn', name);
  };
  return <Row title={name} note={again ? 'They have to be switched on again.' : undefined} end={<Toggle label={`Notifications of ${name}`} checked={on} busy={asking && !choice} onChange={change} />} />;
}

/** What this PC tells here. The words are his; the kinds are the PC's (contracts 19.1). */
function What({ link }: { link: Link }) {
  const { name } = link.pc;
  const { choice, again } = pushes.use()[name] ?? {};
  if (!choice?.sub || again) return null;
  const others = getConfig().pcs.filter((pc) => pc.name !== name).map((pc) => pc.name);
  const words: Record<string, [string, string?]> = {
    access: ['Access', 'New devices, wrong PINs, a browser that asks'], change: ['A change went back'], job: ['A long job or command has ended'], disk: ['A disk is nearly full'],
    away: [others.length === 1 ? `${others[0]} does not answer` : 'Another PC does not answer'],
    forward: [`${name}'s own notifications`, 'They can show private messages on the lock screen.'],
  };
  const kinds = choice.kinds ?? [];
  return (
    <Section title={`What ${name} tells you here`}>
      {choice.all.filter(({ kind }) => words[kind]).map(({ kind }) => (
        <Row key={kind} title={words[kind][0]} note={words[kind][1]} end={(
          <Toggle label={words[kind][0]} checked={kinds.includes(kind)} onChange={(on) => choose(link, { kind, on })} />
        )} />
      ))}
      <QuietHours value={choice.quiet} onChange={(quiet) => choose(link, { quiet })} />
      <Test link={link} choice={choice} />
    </Section>
  );
}

function Test({ link, choice }: { link: Link; choice: PushChoice }) {
  const [said, setSaid] = useState<string | null>(null);
  useEffect(() => setSaid(null), [choice.sub]);
  const look = isPhone ? `notifications of ${APP_NAME} (or Chrome), Do not disturb, battery saving` : 'notifications of the browser, Do not disturb';
  return (
    <div className={css.test}>
      <Button icon={IconSend} onClick={async () => { setSaid(null); setSaid(await sendTest(link) ?? `Sent. Did it arrive? If not, look into the settings of the ${device()}: ${look}.`); }}>Send a test</Button>
      <p role="status">{said}</p>
    </div>
  );
}

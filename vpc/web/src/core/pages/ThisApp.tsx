import { IconDevices, IconFingerprint, IconKey, IconLock, IconPassword, IconPlugOff, IconDeviceMobileVibration } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { askNewPin } from '../act/ask.tsx';
import { lockEverything } from '../act/lockAll.ts';
import { runAct } from '../act/runAct.tsx';
import { offerPasskey, requestUnlock, switchFingerprint } from '../act/unlock.tsx';
import { Button } from '../kit/Button.tsx';
import { Row, Section, Toggle } from '../kit/Rows.tsx';
import { Screen } from '../kit/Screen.tsx';
import { passkeysWork } from '../lib/passkey.ts';
import { onPcs } from '../lib/pcwords.ts';
import { getConfig, getLinks } from '../state/app.ts';
import { APP_NAME } from '../name.ts';
import { useAllStates, useLink, useLinkState, usePc } from '../state/hooks.ts';
import { usePref, setPref } from '../state/prefs.ts';
import { LoginSection } from '../login/LoginSection.tsx';
import { SignOutSection } from '../login/SignOut.tsx';
import { InstallRow } from '../pwa/Install.tsx';
import { go } from '../state/nav.ts';
import { updateNow } from '../pwa/NewVersion.tsx';
import { Notifications } from '../pwa/Notifications.tsx';
import { newBuild, OWN_BUILD } from '../shell/newBuild.ts';
import { shortcuts } from '../shell/useKeys.ts';
import { systemOf, useSystem } from '../system.ts';
import { dropFingerprint, fingerprintName, fingerprintReady } from '../telegram/biometric.ts';
import { inTelegram, isPhone } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import { useOwnPageMissing } from './OwnPage.tsx';
import { hisPhone } from './held.ts';
import css from './pages.module.css';

export function ThisApp() {
  const pc = usePc();
  const link = useLink();
  const system = useSystem();
  const haptics = usePref('haptics', true);
  const states = useAllStates();
  const next = newBuild.use();
  const connected = getLinks().filter(({ pc: { name } }) => ['ready', 'locked'].includes(states.get(name)!.state));
  const answered = useRef(false);
  if (!link) return null;
  const { pinSet, state } = states.get(pc.name)!;
  const absent = state === 'offline' ? `${pc.name} does not answer.` : null;
  if (state === 'ready') answered.current = true;
  // Keys of the web login that were read go grey. Opened when the PC was gone already, it has only its ways out, which stay.
  const greyed = state === 'offline' && answered.current;
  return (
    <Screen title="This app">
      <Section title={`Unlocking ${pc.name}`}>
        <Row icon={IconPassword} title={pinSet ? 'Change the PIN' : 'Set a PIN'} absent={absent} onClick={() => changePin(link)} />
        <Quicker link={link} absent={absent} />
      </Section>
      <Section title="This device">
        {isPhone && inTelegram && (
          <Row icon={IconDeviceMobileVibration} title="Vibration" end={<Toggle label="Vibration" checked={haptics} onChange={(on) => setPref('haptics', on)} />} />
        )}
        {!states.get(pc.name)!.guest && <InstallRow />}
        {connected.map(({ pc: { name } }) => {
          const { ready } = states.get(name)!;
          return <Row key={name} title={`Version on ${name}`} value={ready?.build} note={ready?.pc.os} />;
        })}
        <Row title="Version of this page" value={next ? undefined : OWN_BUILD} note={next ? `${OWN_BUILD}. ${getConfig().pc} has ${next.build}.` : `From ${getConfig().pc}`}
          end={next && <Button kind="primary" onClick={updateNow}>Update now</Button>} />
      </Section>
      {inTelegram && <fieldset className={css.told} disabled={greyed}><LoginSection /></fieldset>}
      {!inTelegram && states.get(pc.name)!.lookUntil !== null && <SignOutSection link={link} />}
      <Section>
        <Row icon={IconDevices} title="Your PCs" value={String(getConfig().pcs.length)} onClick={() => go([pc.name, 'settings', 'pcs'])} />
      </Section>
      <Notifications />
      {!isPhone && (
        <Section title="Keyboard">
          <dl className={css.keys}>{shortcuts(system).map(([keys, what]) => <Pair key={keys} keys={keys} what={what} />)}</dl>
        </Section>
      )}
      <Section title="Closing the door">
        <Row icon={IconLock} title="Lock everything" note={`${onPcs(connected.length ? connected.map((one) => one.pc.name) : [pc.name])}. ${goesOn(connected.length ? connected : [link])}`} onClick={lockEverything} />
        <TurnOff link={link} />
      </Section>
      <Section title="What protects you">
        <div className={css.honest}>
          <p>This page comes directly from the PC. The Docketrun server passes encrypted data: it can cut the connection, not read it.</p>
          {connected.filter(({ pc: { name } }) => states.get(name)!.ready?.pc.caa === false).map(({ pc: { name } }) => (
            <p key={name}>But for {name} the DNS entry that stops this server from getting a certificate of its own is not set yet. Until then whoever
              controls it could stand between you and {name} and take your PIN.</p>
          ))}
          <p>Whoever controls the PC, the DNS of docketrun.in, or this device and its browser extensions can see what you do here.</p>
          <p>The PIN protects against somebody from outside, not against programs already running on the PC.</p>
        </div>
      </Section>
    </Screen>
  );
}

const Pair = ({ keys, what }: { keys: string; what: string }) => <><dt><kbd>{keys}</kbd></dt><dd>{what}</dd></>;

/** A Windows PC has PowerShell where the others have a terminal. */
function goesOn(links: Link[]): string {
  const windows = links.map((link) => systemOf(link.pc, link.get()).system === 'windows');
  const names = ['Programs', ...(windows.includes(false) ? ['terminals'] : []), ...(windows.includes(true) ? ['PowerShell'] : [])];
  return `${new Intl.ListFormat('en-GB').format(names)} go on running.`;
}

/** Unlocked first: who has the old PIN wrong hears it before he has typed the new one twice. The first PIN is set by the unlock sheet itself. */
async function changePin(link: Link): Promise<void> {
  const { pinSet } = link.get();
  if (!await requestUnlock(link) || !pinSet) return;
  const newPin = await askNewPin(link.pc);
  if (newPin) await runAct(link, 'auth.pin.change', {}, { newPin });
}

/** Fingerprint on a phone in Telegram, a passkey in a browser. */
function Quicker({ link, absent }: { link: Link; absent: string | null }) {
  const { methods } = useLinkState();
  const [finger, setFinger] = useState(false);
  useEffect(() => { void fingerprintReady().then(setFinger); }, []);
  if (finger) {
    const on = methods.includes('bio');
    return (
      <Row icon={IconFingerprint} title={`Unlock with ${fingerprintName()}`} absent={absent} end={(
        <Toggle label={`Unlock with ${fingerprintName()}`} checked={on} onChange={async (next) => {
          if (next) { await switchFingerprint(link); return; }
          await runAct(link, 'auth.bio.remove');
          await dropFingerprint(link.pc.name);
        }} />
      )} />
    );
  }
  if (inTelegram || !passkeysWork()) return null;
  return methods.includes('passkey')
    ? <Row icon={IconKey} title="Passkey" value="In use" />
    : <Row icon={IconKey} title="Unlock with a passkey" note="Fingerprint or face, checked by this device" absent={absent} onClick={() => offerPasskey(link)} />;
}

/** On the first PC this takes the page of the others along, so the question says where they open then. */
function TurnOff({ link }: { link: Link }) {
  const states = useAllStates();
  const other = getConfig().pc === link.pc.name
    ? getLinks().find(({ pc }) => pc.name !== link.pc.name && ['ready', 'locked'].includes(states.get(pc.name)!.state)) : undefined;
  return other ? <TurnOffWith link={link} other={other} /> : <TurnOffRow link={link} note="" />;
}

function TurnOffWith({ link, other }: { link: Link; other: Link }) {
  const missing = useOwnPageMissing(other);
  const phone = hisPhone();
  const note = ` This page goes with it: ${other.pc.name} then opens only at ${other.pc.host}, to which the chat's buttons lead.${
    missing ? ` ${phone.charAt(0).toUpperCase()}${phone.slice(1)} is not connected there yet.` : ''}`;
  return <TurnOffRow link={link} note={note} />;
}

const TurnOffRow = ({ link, note }: { link: Link; note: string }) => {
  const away = useLinkState(link.pc.name).state === 'offline';
  const off = () => {
    // The question of the PC names `sudo vpc on`; a PC of Windows has no such command (contracts 24 names no other).
    const asks = systemOf(link.pc, link.get()).system === 'windows'
      ? link.get().actions.get('vpc.off')?.before?.replace('Only sudo vpc on at the PC turns it on again.', 'Start it again at {pc} itself.') : undefined;
    return runAct(link, 'vpc.off', {}, { vars: { note }, before: asks });
  };
  return (
    <Row icon={IconPlugOff} title={`Turn off ${APP_NAME}`} note={`Closes the door of ${link.pc.name} until somebody opens it at the PC`} danger={!away}
      absent={away ? `${link.pc.name} does not answer: its door cannot be closed from here.` : null} onClick={off} />
  );
};

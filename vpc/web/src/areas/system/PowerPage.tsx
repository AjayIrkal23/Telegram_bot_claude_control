import { useState } from 'react';
import { Button, Choice, formatTime, Row, Screen, Section, SettingRows, useAct, useLinkState, usePc } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { NoAnswer } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { useNever } from '../overview/useNever.ts';
import { Keys } from './Keys.tsx';
import own from './power.module.css';
import { usedNote } from './quick.tsx';
import { Sessions } from './Sessions.tsx';
import type { SessionRow } from './types.ts';

const DELAYS = [
  { v: 0, label: 'In 10 seconds' }, { v: 1, label: 'In 1 minute' }, { v: 5, label: 'In 5 minutes' }, { v: 15, label: 'In 15 minutes' }, { v: 60, label: 'In 1 hour' },
];
const DESKTOP = [
  ['power.lock', 'Lock desktop'], ['power.unlock', 'Unlock desktop'], ['power.screen_off', 'Screens off'], ['power.screen_on', 'Screens on'],
  ['power.logout', 'Log out'],
] as const;

/** The signal that starts another PC. One that answers this page is on. */
function Wake({ name }: { name: string }) {
  const act = useAct();
  const { state } = useLinkState(name);
  const away = useLinkState().state === 'offline';          // this PC, which would send it
  const on = state === 'ready' || state === 'locked';
  return <Row title={`Switch ${name} on`} absent={on ? 'It is on.' : null} end={<Button disabled={away} onClick={() => act('power.wake', { name })}>Send signal</Button>} />;
}

/** Restart and power off (planned ones with Cancel), the desktop, the power settings, who is logged in. */
export function PowerPage() {
  const pc = usePc();
  const { state, caps, changes, actions } = useLinkState();
  const away = state === 'offline';
  const planned = changes.filter((change) => change.kind === 'count');
  const act = useAct();
  const never = useNever();
  const [delay, setDelay] = useState(0);
  const sessions = useAsked<{ rows: SessionRow[] }>('sessions');
  const note = pc.shared ? usedNote(sessions.data?.rows) : '';
  const when = DELAYS.find(({ v }) => v === delay)!.label.toLowerCase();       // "Restart mercy in 5 minutes?"
  const run = (id: string, args: object = {}) => () => act(id, args, { vars: { note, when } });
  const wake = actions.has('power.wake') && Array.isArray(caps.wake) ? caps.wake : [];
  const desktop = DESKTOP.filter(([id]) => actions.has(id));
  const halts = actions.has('power.reboot') || actions.has('power.off');

  return (
    <Screen title="Power">
      {never ? <NoAnswer /> : <Silent />}
      {(halts || planned.length > 0) && (
        <Section title={`Restart or switch off ${pc.name}`}>
          {planned.map((change) => (
            <Row key={change.id} title={`${change.what} at ${formatTime(change.endsAt / 1000)}`} note="Cancel it to plan another one."
              end={<Button disabled={away} onClick={() => act(change.undo_act ?? 'power.cancel')}>Cancel</Button>} />
          ))}
          {/* The PC takes only one plan at a time, and would say so only after the held button and the PIN. */}
          {!planned.length && (
            <>
              <Choice label="When" value={delay} options={DELAYS} onChange={setDelay} />
              <Keys onPage className={own.keys}>
                {actions.has('power.reboot') && <Button kind="danger" onClick={run('power.reboot', { delay_min: delay })}>Restart {pc.name}</Button>}
                {actions.has('power.off') && <Button kind="danger" onClick={run('power.off', { delay_min: delay })}>Switch {pc.name} off</Button>}
              </Keys>
            </>
          )}
        </Section>
      )}
      {desktop.length > 0 && (
        <Section title="Desktop">
          {caps.desktop ? (
            <Keys onPage className={own.keys}>
              {desktop.map(([id, label]) => <Button key={id} kind={id === 'power.logout' ? 'danger' : 'soft'} onClick={run(id)}>{label}</Button>)}
            </Keys>
          ) : <Row title="Lock, screens and log out"                                  // a server has no desktop to log in to
            absent={caps.gnome === false ? `${pc.name} has no desktop.` : `Nobody is logged in at ${pc.name}, so there is no desktop.`} />}
        </Section>
      )}
      {!never && (
        <Section note={pc.shared ? 'A server is never put to sleep.' : 'Sleep is not offered from afar.'}>
          <SettingRows panel="power" />
        </Section>
      )}
      {wake.length > 0 && <Section title="Other PCs">{wake.map((name) => <Wake key={name} name={name} />)}</Section>}
      <Sessions rows={sessions.data?.rows} error={sessions.error} stale={sessions.stale} again={sessions.again} />
    </Screen>
  );
}

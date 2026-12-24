import { useState } from 'react';
import { Button, Choice, formatTime, Row, Screen, Section, SettingRows, useAct, usePc, useSession, useTopic } from '../../core/index.ts';
import { Sessions } from './Sessions.tsx';
import type { Planned, SessionRow } from './types.ts';
import css from './system.module.css';
import { usedNote } from './quick.tsx';

const DELAYS = [
  { v: 0, label: 'In 10 seconds' }, { v: 1, label: 'In 1 minute' }, { v: 5, label: 'In 5 minutes' }, { v: 15, label: 'In 15 minutes' }, { v: 60, label: 'In 1 hour' },
];

/** Restart and power off (planned ones with Cancel), the desktop, the power settings, who is logged in. */
export function PowerPage() {
  const pc = usePc();
  const session = useSession();
  const { caps } = session;
  // The core keeps the planned changes of a PC beside its session; the contract's type does not name them.
  const planned = ((session as unknown as { changes?: Planned[] }).changes ?? []).filter((change) => change.kind === 'count');
  const act = useAct();
  const [delay, setDelay] = useState(0);
  const sessions = useTopic<{ rows: SessionRow[] }>('sessions');
  const note = pc.shared ? usedNote(sessions.data?.rows) : '';
  const run = (id: string, args: object = {}) => () => act(id, args, { vars: { note } });
  const wake = Array.isArray(caps.wake) ? caps.wake : [];

  return (
    <Screen title="Power">
      {planned.map((change) => (
        <Section key={change.id}>
          <Row title={`${change.what} at ${formatTime(change.endsAt / 1000)}`} note="Planned for this PC"
            end={<Button onClick={() => act(change.undo_act ?? 'power.cancel')}>Cancel</Button>} />
        </Section>
      ))}
      <Section title={`Restart or switch off ${pc.name}`}>
        <Choice label="When" value={delay} options={DELAYS} onChange={setDelay} />
        <div className={css.buttons}>
          <Button kind="danger" onClick={run('power.reboot', { delay_min: delay })}>Restart</Button>
          <Button kind="danger" onClick={run('power.off', { delay_min: delay })}>Switch off</Button>
        </div>
      </Section>
      {Boolean(caps.desktop) && (
        <Section title="Desktop">
          <div className={css.buttons}>
            <Button onClick={run('power.lock')}>Lock desktop</Button>
            <Button onClick={run('power.unlock')}>Unlock desktop</Button>
            <Button onClick={run('power.screen_off')}>Screens off</Button>
            <Button onClick={run('power.screen_on')}>Screens on</Button>
            <Button onClick={run('power.logout')}>Log out</Button>
          </div>
        </Section>
      )}
      <div className={css.block}><SettingRows panel="power" /></div>
      <p className={css.note}>{pc.shared ? 'A server is never put to sleep.' : 'Sleep is not offered from afar.'}</p>
      {wake.length > 0 && (
        <Section title="Other PCs">
          {wake.map((name) => (
            <Row key={name} title={`Switch ${name} on`} end={<Button onClick={() => act('power.wake', { name })}>Send signal</Button>} />
          ))}
        </Section>
      )}
      <Sessions rows={sessions.data?.rows} error={sessions.error} />
    </Screen>
  );
}

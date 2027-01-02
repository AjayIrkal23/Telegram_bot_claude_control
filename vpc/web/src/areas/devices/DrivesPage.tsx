import { useState } from 'react';
import { Badge, Button, Empty, formatBytes, Row, Section, Sheet, usePc, useSession, type VpcError } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { DevicePage, useAway, useHas } from './common.tsx';
import css from './dev.module.css';
import type { Drive } from './types.ts';
import { useSet } from './useSet.ts';

export function DrivesPage() {
  return <DevicePage<{ rows: Drive[] }> title="Drives" topic="drives">{(data) => <Inside rows={data.rows} />}</DevicePage>;
}

function Inside({ rows }: { rows: Drive[] }) {
  const pc = usePc();
  const usable = rows.filter((d) => d.removable && !d.system);
  const own = rows.filter((d) => !d.removable || d.system);
  return (
    <>
      {usable.length ? usable.map((drive) => <Removable key={drive.id} drive={drive} />) : <Empty text={`No removable drive is in ${pc.name}.`} />}
      {own.length > 0 && (
        <div className={css.block}>
          <Section title="Drives of the system" note="These belong to the system, so nothing can be done to them from here.">
            {own.map((d) => (
              <Row key={d.id} title={d.name} note={[formatBytes(d.size), d.fs, d.mounted_at ?? 'not mounted'].filter(Boolean).join(' · ')} />
            ))}
          </Section>
        </div>
      )}
    </>
  );
}

/** An encrypted part that is open. The PC sends it only when no file system lies on it (else that is the row), so there is nothing to mount. */
const isContainer = (drive: Drive): boolean => !drive.locked && /^(crypto_\w+|BitLocker)$/.test(drive.fs);

function state(drive: Drive): string {
  if (drive.locked) return 'Locked';
  if (drive.mounted_at !== null) return 'Open';
  if (isContainer(drive)) return 'Unlocked';
  return drive.fs ? 'Closed' : 'Nothing to open';
}

function Removable({ drive }: { drive: Drive }) {
  const act = useSet('drives');
  const has = useHas();
  const [unlocking, setUnlocking] = useState(false);
  const id = { id: drive.id };
  const vars = { name: drive.name };
  const opened = drive.mounted_at !== null;
  const move = opened ? 'drive.unmount' : 'drive.mount';
  const movable = opened || (Boolean(drive.fs) && !isContainer(drive));
  return (
    <div className={css.block}>
      <Section title={drive.name} action={drive.bus ? <Badge>{drive.bus.toUpperCase()}</Badge> : undefined}>
        <Row title={state(drive)} note={[formatBytes(drive.size), drive.fs, drive.mounted_at].filter(Boolean).join(' · ')} />
        <div className={css.buttons}>
          {drive.locked
            ? has('drive.unlock') && <Button kind="primary" onClick={() => setUnlocking(true)}>Unlock</Button>
            : movable && has(move) && <Button onClick={() => act(move, id)}>{opened ? 'Unmount' : 'Mount'}</Button>}
          {drive.ejectable && has('drive.eject') && <Button onClick={() => act('drive.eject', id, { vars })}>Eject</Button>}
          {drive.poweroff && has('drive.poweroff') && <Button onClick={() => act('drive.poweroff', id, { vars })}>Power off</Button>}
        </div>
      </Section>
      {unlocking && <Unlock drive={drive} onClose={() => setUnlocking(false)} />}
    </div>
  );
}

/** The passphrase goes sealed to the PC and is kept nowhere here. */
function Unlock({ drive, onClose }: { drive: Drive; onClose: () => void }) {
  const act = useSet('drives');
  const pc = usePc();
  const away = useAway();
  const { unlocked } = useSession();
  const [passphrase, setPassphrase] = useState('');
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState('');
  const send = async () => {
    setBusy(true);
    setWrong('');
    // Said here, a refusal does not cover the field and the button that he needs next. A locked PC has to ask for its PIN first: that is not quiet.
    const quiet = unlocked;
    try {
      await act('drive.unlock', { id: drive.id }, { secret: { passphrase }, quiet });
      setPassphrase('');
      onClose();
    } catch (failed) {
      if (quiet) setWrong((failed as VpcError).msg || `${pc.name} could not unlock it.`);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Sheet open onClose={onClose} title={`Unlock ${drive.name}`} pc={pc.name}>
      <form className={css.form} onSubmit={(event) => { event.preventDefault(); if (passphrase && !busy && !away) void send(); }}>
        <label>Passphrase
          <input type="password" autoComplete="off" value={passphrase} onChange={(event) => setPassphrase(event.target.value)} maxLength={1024} />
        </label>
        {/* The field stays open: the connection may come back while he types. */}
        <Silent />
        {wrong && !away && <p className={css.warn} role="alert">{wrong}</p>}
        <Button submit kind="primary" busy={busy} disabled={!passphrase || away}>Unlock</Button>
      </form>
    </Sheet>
  );
}

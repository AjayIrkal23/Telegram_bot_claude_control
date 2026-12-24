import { useState } from 'react';
import { Badge, Button, Empty, formatBytes, Row, Section, Sheet, useAct, usePc } from '../../core/index.ts';
import { DevicePage, useHas } from './common.tsx';
import css from './dev.module.css';
import type { Drive } from './types.ts';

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

function Removable({ drive }: { drive: Drive }) {
  const act = useAct();
  const has = useHas();
  const [unlocking, setUnlocking] = useState(false);
  const id = { id: drive.id };
  const vars = { name: drive.name };
  const opened = drive.mounted_at !== null;
  const move = opened ? 'drive.unmount' : 'drive.mount';
  return (
    <div className={css.block}>
      <Section title={drive.name} action={drive.bus ? <Badge>{drive.bus}</Badge> : undefined}>
        <Row title={drive.locked ? 'Locked' : opened ? 'Open' : 'Closed'} note={[formatBytes(drive.size), drive.fs, drive.mounted_at].filter(Boolean).join(' · ')} />
        <div className={css.buttons}>
          {drive.locked
            ? has('drive.unlock') && <Button kind="primary" onClick={() => setUnlocking(true)}>Unlock</Button>
            : has(move) && <Button onClick={() => act(move, id)}>{opened ? 'Unmount' : 'Mount'}</Button>}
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
  const act = useAct();
  const pc = usePc();
  const [passphrase, setPassphrase] = useState('');
  const send = async () => {
    await act('drive.unlock', { id: drive.id }, { secret: { passphrase } });
    setPassphrase('');
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={`Unlock ${drive.name}`} pc={pc.name}>
      <form className={css.form} onSubmit={(event) => { event.preventDefault(); if (passphrase) void send().catch(() => {}); }}>
        <label>Passphrase
          <input type="password" autoComplete="off" value={passphrase} onChange={(event) => setPassphrase(event.target.value)} maxLength={1024} />
        </label>
        <Button submit kind="primary" disabled={!passphrase}>Unlock</Button>
      </form>
    </Sheet>
  );
}

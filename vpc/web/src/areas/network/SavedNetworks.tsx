import { useState } from 'react';
import { Button, Choice, ErrorState, Loading, QrCode, Row, Section, Sheet, Toggle, useAct, usePc, useTopic } from '../../core/index.ts';
import { useHas } from './common.tsx';
import css from './net.module.css';
import type { Saved, SavedList } from './types.ts';

const METERED = [{ v: 'unknown', label: 'By itself' }, { v: 'yes', label: 'Yes' }, { v: 'no', label: 'No' }];
const RANKS = [{ v: -10, label: 'Lower' }, { v: 0, label: 'Normal' }, { v: 10, label: 'Higher' }, { v: 100, label: 'Highest' }];

/** The networks this PC knows, each with what it does by itself, its password on request, and Forget. */
export function SavedNetworks() {
  const { data, error } = useTopic<SavedList>('net_saved');
  const [picked, setPicked] = useState<string | null>(null);
  if (!data) return error ? <ErrorState error={error} /> : <Loading />;
  const mine = data.rows.filter((row) => row.type === 'wifi');
  const found = mine.find((row) => row.uuid === picked);
  return (
    <>
      <Section title="Saved networks">
        {mine.map((row) => (
          <Row key={row.uuid} title={row.name} note={row.active ? 'In use' : row.autoconnect ? 'Joined by itself' : 'Joined by hand'} onClick={() => setPicked(row.uuid)} />
        ))}
        {!mine.length && <p className={css.pad}>No network is saved.</p>}
      </Section>
      {found && <SavedSheet net={found} onClose={() => setPicked(null)} />}
    </>
  );
}

function SavedSheet({ net, onClose }: { net: Saved; onClose: () => void }) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  const [shared, setShared] = useState<{ password: string; qr: string } | null>(null);
  const vars = { name: net.name };
  const priority = RANKS.some((r) => r.v === net.priority) ? RANKS : [...RANKS, { v: net.priority, label: `${net.priority}` }];
  const share = async () => setShared(await act('net.wifi.share', { uuid: net.uuid }, { vars }));
  return (
    <Sheet open onClose={onClose} title={net.name} pc={pc.name}>
      <Section>
        {has('net.autoconnect') && (
          <>
            <Row title="Join by itself" end={<Toggle label="Join by itself" checked={net.autoconnect}
              onChange={(on) => act('net.autoconnect', { uuid: net.uuid, on, priority: net.priority }, { vars })} />} />
            <Choice label="Priority" value={net.priority} options={priority}
              onChange={(value) => act('net.autoconnect', { uuid: net.uuid, on: net.autoconnect, priority: value }, { vars })} />
          </>
        )}
        {has('net.metered') && <Choice label="Data is limited" value={net.metered} options={METERED} onChange={(value) => act('net.metered', { uuid: net.uuid, value }, { vars })} />}
      </Section>
      <div className={css.buttons}>
        {has('net.wifi.share') && <Button onClick={share}>Show password</Button>}
        {has('net.wifi.forget') && <Button kind="danger" onClick={async () => { await act('net.wifi.forget', { uuid: net.uuid }, { vars }); onClose(); }}>Forget</Button>}
      </div>
      {shared && (
        <div className={css.center}>
          {shared.password ? <p className={css.password}>{shared.password}</p> : <p>This network has no password.</p>}
          <QrCode text={shared.qr} label={`QR code that joins ${net.name}`} />
        </div>
      )}
    </Sheet>
  );
}

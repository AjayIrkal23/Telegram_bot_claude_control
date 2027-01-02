import { useEffect, useRef, useState } from 'react';
import { Button, Choice, QrCode, Row, Section, Sheet, Toggle, useAct, usePc, useSession } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Failed, useHas, useUntil } from './common.tsx';
import css from './net.module.css';
import type { Saved, SavedList } from './types.ts';

const METERED = [{ v: 'unknown', label: 'By itself' }, { v: 'yes', label: 'Yes' }, { v: 'no', label: 'No' }];
const RANKS = [{ v: -10, label: 'Lower' }, { v: 0, label: 'Normal' }, { v: 10, label: 'Higher' }, { v: 100, label: 'Highest' }];

/** The networks this PC knows, each with what it does by itself, its password on request, and Forget. `only`: nothing but Wi-Fi leads out. */
export function SavedNetworks({ only }: { only: boolean }) {
  const { data, error, again } = useAsked<SavedList>('net_saved');
  const [picked, setPicked] = useState<string | null>(null);
  const sent = useRef(new Map<string, Join>());         // by uuid, here because it has to outlive the sheet
  const mine = data?.rows.filter((row) => row.type === 'wifi') ?? [];
  const until = useUntil(mine);
  const close = (uuid: string) => setPicked((now) => (now === uuid ? null : now));       // he may have opened another one meanwhile
  if (!data) return <Unread error={error} again={again} part />;
  const found = mine.find((row) => row.uuid === picked);
  return (
    <>
      <Failed error={error} again={again} />
      <Section title="Saved networks">
        {mine.map((row) => (
          <Row key={row.uuid} title={row.name} note={row.active ? 'In use' : row.autoconnect ? 'Joined by itself' : 'Joined by hand'} onClick={() => setPicked(row.uuid)} />
        ))}
        {!mine.length && <p className={css.pad}>No network is saved.</p>}
      </Section>
      {found && (
        <SavedSheet net={found} only={only} sent={sent.current} onClose={() => close(found.uuid)}
          shown={({ on, priority }) => until((now) => now.some((row) => row.uuid === found.uuid && row.autoconnect === on && row.priority === priority))}
          gone={() => until((now) => !now.some((row) => row.uuid === found.uuid))} />
      )}
    </>
  );
}

type Join = { on: boolean; priority: number };
type SheetProps = { net: Saved; only: boolean; sent: Map<string, Join>; onClose: () => void; shown: (join: Join) => Promise<void>; gone: () => Promise<void> };

/** `shown` waits until the list has what was sent, `gone` until it has this network no longer: both also after the sheet was closed. */
function SavedSheet({ net, only, sent, onClose, shown, gone }: SheetProps) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  const { unlocked } = useSession();
  const until = useUntil(net);
  const [shared, setShared] = useState<{ password: string; qr: string } | null>(null);
  // A password that was shown goes with the lock, and does not come back with the unlock.
  useEffect(() => { if (!unlocked) setShared(null); }, [unlocked]);
  const vars = { name: net.name };
  const priority = RANKS.some((r) => r.v === net.priority) ? RANKS : [...RANKS, { v: net.priority, label: `${net.priority}` }];
  const share = async () => setShared(await act('net.wifi.share', { uuid: net.uuid }, { vars }));
  // What was sent last counts until the list shows it: the PC takes both each time, so the old value would take the other back.
  const join = async (change: Partial<Join>) => {
    const next = { on: net.autoconnect, priority: net.priority, ...sent.get(net.uuid), ...change };
    sent.set(net.uuid, next);
    try {
      await act('net.autoconnect', { uuid: net.uuid, ...next }, { vars });
      await shown(next);
    } finally {
      if (sent.get(net.uuid) === next) sent.delete(net.uuid);    // shown, not done, or never to be shown: the list counts again
    }
  };
  const forget = async () => {
    const note = !net.active ? ''
      : only ? ` ${pc.name} uses this network now and has no other link: it does not answer until the network comes back by itself after 60 s.`
        : ` ${pc.name} uses this network now. It comes back after 60 s unless you keep it.`;
    await act('net.wifi.forget', { uuid: net.uuid }, { vars: { ...vars, note } });
    if (!net.active) await gone();             // the one in use leaves the list only with Keep, and he may never press that
    onClose();
  };
  const limit = async (value: string) => {
    await act('net.metered', { uuid: net.uuid, value }, { vars });
    await until((now) => now.metered === value);
  };
  return (
    <Sheet open onClose={onClose} title={net.name} pc={pc.name}>
      <Section>
        {has('net.autoconnect') && (
          <>
            <Row title="Join by itself" end={<Toggle label="Join by itself" checked={net.autoconnect} onChange={(on) => join({ on })} />} />
            {/* Which one is joined first: it means nothing for one that is never joined by itself. */}
            {net.autoconnect && <Choice label="Priority" value={net.priority} options={priority} onChange={(rank) => join({ priority: rank })} />}
          </>
        )}
        {has('net.metered') && <Choice label="Data is limited" value={net.metered} options={METERED} onChange={limit} />}
      </Section>
      <div className={css.buttons}>
        {has('net.wifi.share') && <Button onClick={shared ? () => setShared(null) : share}>{shared ? 'Hide the password' : 'Show password'}</Button>}
        {has('net.wifi.forget') && <Button kind="danger" onClick={forget}>Forget</Button>}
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

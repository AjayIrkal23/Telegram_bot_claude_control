import { useState } from 'react';
import { Button, Row, Section, Toggle, useAct, useSession } from '../../core/index.ts';
import type { Updates } from './types.ts';
import { WORDS } from './words.ts';

/** Snaps and firmware. With `listOnly` nothing can be started, nor while another package job runs (`busy`). */
export function OtherUpdates({ data, listOnly, busy }: { data: Updates; listOnly: boolean; busy: boolean }) {
  const act = useAct();
  const { actions } = useSession();
  const snaps = !listOnly && actions.has('pkg.snap.refresh');
  const firmware = !listOnly && !busy && actions.has('pkg.firmware.update');
  const refresh = (name?: string) => (name ? act('pkg.snap.refresh', { name }, { vars: { name }, before: 'Update {name} on {pc}?' }) : act('pkg.snap.refresh'));
  return (
    <>
      {data.snap.length > 0 && (
        <Section title={`${WORDS.snaps}: ${data.snap.length}`} action={snaps ? <Button disabled={busy} onClick={() => refresh()}>Refresh all</Button> : undefined}>
          {data.snap.map((snap) => (
            <Row key={snap.name} title={snap.name} note={`to ${snap.version}`} onClick={snaps && !busy ? () => refresh(snap.name) : undefined} />
          ))}
        </Section>
      )}
      {data.firmware.length > 0 && (
        <Section title="Firmware">
          {data.firmware.map((device) => (
            <Row key={device.device} title={device.name} note={`${device.from} to ${device.to}`}
              onClick={firmware ? () => act('pkg.firmware.update', { device: device.device }) : undefined} />
          ))}
        </Section>
      )}
    </>
  );
}

/** With `listOnly` the switch only turns off. `away`: the PC does not answer. */
export function AutomaticUpdates({ data, listOnly, away, onChanged }: { data: Updates; listOnly: boolean; away: boolean; onChanged: () => void }) {
  const act = useAct();
  const { actions } = useSession();
  // What the PC has confirmed stands until the list was read again, which takes apt 18 s on girni.
  const [said, setSaid] = useState<{ on: boolean; over: Updates } | null>(null);
  const auto = said?.over === data ? said.on : data.auto;
  const change = async (on: boolean) => { await act('sys.auto_updates', { on }); setSaid({ on, over: data }); onChanged(); };
  if (!actions.has('sys.auto_updates')) return null;
  return (
    <Section>
      <Row title="Automatic updates" note={auto ? 'Security updates install by themselves.' : 'Nothing installs by itself.'}
        end={<Toggle label="Automatic updates" checked={auto} disabled={away || (listOnly && !auto)} onChange={change} />} />
    </Section>
  );
}

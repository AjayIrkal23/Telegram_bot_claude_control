import { Button, Row, Section, Toggle, useAct } from '../../core/index.ts';
import type { Updates } from './types.ts';
import { WORDS } from './words.ts';

/** Automatic updates, snaps and firmware. With `list_only` the switch only turns off and nothing else can be started. */
export function OtherUpdates({ data, listOnly, onChanged }: { data: Updates; listOnly: boolean; onChanged: () => void }) {
  const act = useAct();
  const automatic = async (on: boolean) => { await act('sys.auto_updates', { on }); onChanged(); };
  return (
    <>
      <Section>
        <Row title="Automatic updates" note={data.auto ? 'Security updates install by themselves.' : 'Nothing installs by itself.'}
          end={<Toggle label="Automatic updates" checked={data.auto} disabled={listOnly && !data.auto} onChange={automatic} />} />
      </Section>
      {data.snap.length > 0 && (
        <Section title={WORDS.snaps} action={listOnly ? undefined : <Button onClick={() => act('pkg.snap.refresh', {}, { vars: { note: '' } })}>Refresh all</Button>}>
          {data.snap.map((snap) => (
            <Row key={snap.name} title={snap.name} value={snap.version}
              onClick={listOnly ? undefined : () => act('pkg.snap.refresh', { name: snap.name }, { vars: { note: '' } })} />
          ))}
        </Section>
      )}
      {data.firmware.length > 0 && (
        <Section title="Firmware">
          {data.firmware.map((device) => (
            <Row key={device.device} title={device.name} note={`${device.from} to ${device.to}`}
              onClick={listOnly ? undefined : () => act('pkg.firmware.update', { device: device.device })} />
          ))}
        </Section>
      )}
    </>
  );
}

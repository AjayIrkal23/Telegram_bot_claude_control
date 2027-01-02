import { useState } from 'react';
import { Button, Row, Section, Sheet, Toggle, usePc } from '../../core/index.ts';
import { nearby, stopsNote } from './bluetooth.ts';
import { DevicePage, Told, useHas } from './common.tsx';
import css from './dev.module.css';
import type { Bluetooth, BtDevice } from './types.ts';
import { useSet } from './useSet.ts';

export function BluetoothPage() {
  return <DevicePage<Bluetooth> title="Bluetooth" topic="bt">{(data) => <Inside data={data} />}</DevicePage>;
}

function Inside({ data }: { data: Bluetooth }) {
  const act = useSet('bt');
  const has = useHas();
  const pc = usePc();
  const [picked, setPicked] = useState<string | null>(null);
  const found = data.devices.find((d) => d.address === picked);
  if (!data.present) return <p className={css.note}>{pc.name} has no Bluetooth adapter.</p>;
  const paired = data.devices.filter((d) => d.paired);
  const others = nearby(data);
  return (
    <>
      <Section>
        <Row title="Bluetooth" note={data.powered ? 'On' : 'Off'}
          end={has('bt.power') ? <Toggle label="Bluetooth" checked={data.powered} onChange={(on) => act('bt.power', { on }, { vars: { note: stopsNote(data) } })} /> : undefined} />
        {data.powered && has('bt.discoverable') && (
          <Row title={data.discoverable ? 'Visible to others now' : 'Visible to others'} note={data.discoverable ? undefined : 'For 3 minutes'}
            end={<Toggle label="Visible to others" checked={data.discoverable} onChange={(on) => act('bt.discoverable', { on })} />} />
        )}
      </Section>
      {data.powered && (
        <>
          <Group title="Paired devices" rows={paired} onPick={setPicked} empty="Nothing is paired." />
          <div className={`${css.block} ${css.near}`}>
            <Section title="Found nearby" action={has('bt.scan')
              ? <Button onClick={() => act('bt.scan', { on: !data.scanning })}>{data.scanning ? 'Stop' : 'Search'}</Button> : undefined}
              note={data.scanning ? 'Searching for up to 60 seconds.' : undefined}>
              {others.map((d) => (
                <Row key={d.address} title={d.name} note={d.rssi !== null ? `${d.rssi} dBm` : undefined}
                  end={has('bt.pair') ? <Button label={`Pair ${d.name}`} onClick={() => act('bt.pair', { address: d.address })}>Pair</Button> : undefined} />
              ))}
              {!others.length && <p className={css.pad}>{data.scanning ? 'Nothing found yet.' : 'Press Search to look for devices.'}</p>}
            </Section>
          </div>
        </>
      )}
      {found && <DeviceSheet device={found} onClose={() => setPicked(null)} />}
    </>
  );
}

function Group({ title, rows, onPick, empty }: { title: string; rows: BtDevice[]; onPick: (address: string) => void; empty: string }) {
  return (
    <div className={css.block}>
      <Section title={title}>
        {rows.map((d) => (
          <Row key={d.address} title={d.name} onClick={() => onPick(d.address)}
            note={[d.connected ? 'Connected' : 'Not connected', d.battery !== null && `battery ${d.battery} %`, d.blocked && 'blocked'].filter(Boolean).join(' · ')} />
        ))}
        {!rows.length && <p className={css.pad}>{empty}</p>}
      </Section>
    </div>
  );
}

function DeviceSheet({ device, onClose }: { device: BtDevice; onClose: () => void }) {
  const act = useSet('bt');
  const has = useHas();
  const pc = usePc();
  const address = { address: device.address };
  const linkId = device.connected ? 'bt.disconnect' : 'bt.connect';
  return (
    <Sheet open onClose={onClose} title={device.name} pc={pc.name}>
      <Told>
        <Section>
          <Row title="Address" note={device.address} />
          {has('bt.trust') && <Row title="Trusted" note="May connect by itself" end={<Toggle label="Trusted" checked={device.trusted} onChange={(on) => act('bt.trust', { ...address, on })} />} />}
          {has('bt.block') && <Row title="Blocked" note={`${pc.name} refuses it`} end={<Toggle label="Blocked" checked={Boolean(device.blocked)} onChange={(on) => act('bt.block', { ...address, on })} />} />}
        </Section>
        <div className={css.buttons}>
          {has(linkId) && <Button kind="primary" onClick={() => act(linkId, address)}>{device.connected ? 'Disconnect' : 'Connect'}</Button>}
          {has('bt.forget') && <Button kind="danger" onClick={async () => { await act('bt.forget', address, { vars: { name: device.name } }); onClose(); }}>Forget</Button>}
        </div>
      </Told>
    </Sheet>
  );
}

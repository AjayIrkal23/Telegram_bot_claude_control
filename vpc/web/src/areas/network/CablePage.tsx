import { Button, Row, Section, useAct, usePc, usePcs } from '../../core/index.ts';
import { NetPage, useHas } from './common.tsx';
import css from './net.module.css';
import type { Device, Net } from './types.ts';

export function CablePage() {
  return <NetPage title="Cable ports">{(net) => <Cables net={net} />}</NetPage>;
}

const STATE: Record<string, string> = {
  connected: 'Connected', unavailable: 'No cable plugged in', disconnected: 'Not connected', unmanaged: 'Not managed by this PC',
};

export function Reachable({ net }: { net: Net }) {
  const pc = usePc();
  const others = usePcs().filter((one) => one.name !== pc.name).map((one) => one.name);
  const address = (net.devices.find((d) => d.uplink) ?? net.devices[0])?.ip4?.split('/')[0];
  if (!pc.shared || !address) return null;
  return (
    <p className={css.warn}>
      {others.length ? `${others.join(', ')}, its bot and colleagues` : 'Colleagues'} reach {pc.name} at {address}. This app goes out through the server, so Keep works also when they no longer reach it.
    </p>
  );
}

function Cables({ net }: { net: Net }) {
  const act = useAct();
  const has = useHas();
  const cables = net.devices.filter((d) => d.type === 'ethernet');
  const note = (d: Device) => [STATE[d.state] ?? d.state, d.speed_mbps && `${d.speed_mbps} Mbit/s`, d.ip4].filter(Boolean).join(' · ');
  return (
    <>
      <Reachable net={net} />
      <Section note="Turning a port on or off asks first. Off on the link that carries this app goes back by itself.">
        {cables.map((d) => {
          const on = d.uuid !== null;
          return (
            <Row key={d.iface} title={d.iface} mono note={note(d)}
              end={d.readonly || d.state === 'unavailable' || !has('net.device.set') ? undefined
                : <Button label={`${on ? 'Disconnect' : 'Connect'} ${d.iface}`} onClick={() => act('net.device.set', { iface: d.iface, up: !on })}>{on ? 'Disconnect' : 'Connect'}</Button>} />
          );
        })}
        {!cables.length && <p className={css.pad}>This PC has no cable port.</p>}
      </Section>
    </>
  );
}

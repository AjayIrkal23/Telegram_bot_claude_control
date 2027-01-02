import { Button, Row, Section, useAct, usePc, usePcs } from '../../core/index.ts';
import { NetPage, useHas, useUntil } from './common.tsx';
import css from './net.module.css';
import type { Device, Net } from './types.ts';
import { portState } from './words.ts';

export function CablePage() {
  return <NetPage title="Cable ports" nm>{(net) => <Cables net={net} />}</NetPage>;
}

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
  const until = useUntil(net.devices);
  const cables = net.devices.filter((d) => d.type === 'ethernet');
  const usable = (d: Device) => !d.readonly && d.state !== 'unavailable' && has('net.device.set');
  const note = (d: Device) => [portState(d.state), d.speed_mbps && `${d.speed_mbps} Mbit/s`, d.ip4].filter(Boolean).join(' · ');
  const turn = async (iface: string, up: boolean) => {
    await act('net.device.set', { iface, up });
    await until((now) => Boolean(now.find((d) => d.iface === iface)?.uuid) === up);
  };
  return (
    <div className={css.apart}>
      <Reachable net={net} />
      <Section note={cables.some(usable) ? 'Turning a port on goes back in 60 s unless you keep it. So does turning off the link that carries this app.' : undefined}>
        {cables.map((d) => {
          const on = d.uuid !== null;
          return (
            <Row key={d.iface} title={d.iface} mono note={note(d)}
              end={usable(d) ? <Button label={`${on ? 'Disconnect' : 'Connect'} ${d.iface}`} onClick={() => turn(d.iface, !on)}>{on ? 'Disconnect' : 'Connect'}</Button> : undefined} />
          );
        })}
        {!cables.length && <p className={css.pad}>This PC has no cable port.</p>}
      </Section>
    </div>
  );
}

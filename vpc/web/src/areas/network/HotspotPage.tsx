import { useState } from 'react';
import { Button, Row, Section, useAct, usePc } from '../../core/index.ts';
import { Field, Form, NetPage, useHas, useUntil } from './common.tsx';
import css from './net.module.css';
import type { Net } from './types.ts';
import { onlyWifi } from './words.ts';

export function HotspotPage() {
  return <NetPage title="Hotspot" nm>{(net) => <Hotspot net={net} />}</NetPage>;
}

function Hotspot({ net }: { net: Net }) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  const [ssid, setSsid] = useState(`${pc.name}-hotspot`);
  const [password, setPassword] = useState('');
  const until = useUntil(net);
  if (!net.wifi) return <p className={css.note}>{pc.name} has no Wi-Fi card.</p>;
  const stop = async () => {
    await act('net.hotspot.stop');
    await until((now) => !now.hotspot.active);
  };
  if (net.hotspot.active) {
    return (
      <Section>
        <Row title={net.hotspot.ssid ?? 'Hotspot'} note="On" end={has('net.hotspot.stop') ? <Button onClick={stop}>Stop</Button> : undefined} />
      </Section>
    );
  }
  if (!has('net.hotspot.start')) return null;
  const no = !net.wifi.enabled ? `Wi-Fi is off on ${pc.name}. Turn it on first.`
    : onlyWifi(net.devices) ? `Wi-Fi is the only link of ${pc.name}. A hotspot needs a cable.` : null;
  if (no) return <Section><Row title="Start a hotspot" absent={no} /></Section>;
  const start = async () => {
    await act('net.hotspot.start', { ssid }, { secret: { password } });
    await until((now) => now.hotspot.active);
    setPassword('');
  };
  return (
    <Section title="Share the cable's internet">
      <div className={css.pad}>
        <Form onSend={start} send="Start the hotspot" disabled={!ssid || password.length < 8}>
          <Field label="Name" value={ssid} onChange={setSsid} max={32} />
          <Field label="Password (at least 8)" type="password" value={password} onChange={setPassword} max={63} />
        </Form>
      </div>
    </Section>
  );
}

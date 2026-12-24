import { useEffect, useRef, useState } from 'react';
import { Choice, ErrorState, formatWhen, Loading, Row, Screen, Section, Segmented, Spark, useTopic } from '../../core/index.ts';
import { Strip, useHas, useNet, useQuery } from './common.tsx';
import css from './net.module.css';
import type { Device, History, Use } from './types.ts';
import { amount, kindWord, rate } from './words.ts';

/** Sixty seconds of one port, one point a second: the PC reads every two seconds, so each value fills two. */
function useSeen(devices: Device[] | undefined) {
  const seen = useRef(new Map<string, { rx: number[]; tx: number[] }>());
  const [, draw] = useState(0);
  useEffect(() => {
    devices?.forEach((d) => {
      const one = seen.current.get(d.iface) ?? { rx: [], tx: [] };
      one.rx = [...one.rx, d.rx_bps ?? 0, d.rx_bps ?? 0].slice(-60);
      one.tx = [...one.tx, d.tx_bps ?? 0, d.tx_bps ?? 0].slice(-60);
      seen.current.set(d.iface, one);
    });
    draw((n) => n + 1);
  }, [devices]);
  return seen.current;
}

export function UsagePage() {
  const { data, error } = useNet();
  const seen = useSeen(data?.devices);
  const has = useHas();
  const ports = data?.devices.filter((d) => d.state.startsWith('connected')) ?? [];
  return (
    <Screen title="Usage">
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && <Strip />}
      {data && (
        <Section title="Now">
          {ports.map((d) => (
            <div key={d.iface}>
              <Row title={d.connection ?? d.iface} note={`${kindWord(d.type)} · down ${rate(d.rx_bps)}, up ${rate(d.tx_bps)}`} />
              <div className={css.spark}><Spark label={`Last minute of ${d.iface}`} values={seen.get(d.iface)?.rx ?? []} second={seen.get(d.iface)?.tx ?? []} /></div>
            </div>
          ))}
          {!ports.length && <p className={css.pad}>No port is connected.</p>}
        </Section>
      )}
      <Programs />
      {has('net.history') && data && <Past ports={data.devices.filter((d) => d.type !== 'tun').map((d) => d.iface)} />}
    </Screen>
  );
}

function Programs() {
  const { data, error } = useTopic<Use>('netuse');
  const line = (up: number, down: number) => `down ${rate(down)}, up ${rate(up)}`;
  const apps = data?.apps.filter((a) => a.kind !== 'container') ?? [];
  const boxes = data?.apps.filter((a) => a.kind === 'container') ?? [];
  return (
    <>
      <div className={css.block}>
        <Section title="By program" note="Programs: TCP only. Connections that stay on this PC are not counted.">
          {!data && (error ? <ErrorState error={error} /> : <Loading />)}
          {apps.map((a) => <Row key={`${a.kind} ${a.name}`} title={a.name} note={line(a.up_bps, a.down_bps)} />)}
          {data && <Row title="Other (UDP, short connections)" note={line(data.other.up_bps, data.other.down_bps)} />}
        </Section>
      </div>
      {boxes.length > 0 && (
        <div className={css.block}>
          <Section title="By container" note="All they send and receive, also to each other.">
            {boxes.map((a) => <Row key={a.name} title={a.name} note={line(a.up_bps, a.down_bps)} />)}
          </Section>
        </div>
      )}
    </>
  );
}

function Past({ ports }: { ports: string[] }) {
  const [iface, setIface] = useState(ports[0] ?? '');
  const [period, setPeriod] = useState<'hour' | 'day' | 'month'>('day');
  const shown = ports.includes(iface) ? iface : ports[0] ?? '';
  const { data, error, reload } = useQuery<History>('net.history', { iface: shown, period });
  const label = (start: number) => {
    const date = new Date(start * 1000);
    if (period === 'month') return date.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
    if (period === 'day') return date.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
    return formatWhen(start);
  };
  const rows = [...(data?.rows ?? [])].reverse();
  return (
    <div className={css.block}>
      <Section title="History" note={data?.since ? `Counted since ${new Date(data.since * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}.` : undefined}>
        <div className={css.pad}>
          <Segmented label="Period" value={period} onChange={setPeriod} options={[{ v: 'hour', label: 'Hours' }, { v: 'day', label: 'Days' }, { v: 'month', label: 'Months' }]} />
        </div>
        {ports.length > 1 && <Choice label="Port" value={shown} options={ports.map((v) => ({ v, label: v }))} onChange={setIface} />}
        {!data && (error ? <ErrorState error={error} onRetry={reload} /> : <Loading />)}
        {rows.map((row) => <Row key={row.start} title={label(row.start)} note={`down ${amount(row.rx)}, up ${amount(row.tx)}`} />)}
        {data && !rows.length && <p className={css.pad}>Nothing is counted yet.</p>}
      </Section>
    </div>
  );
}

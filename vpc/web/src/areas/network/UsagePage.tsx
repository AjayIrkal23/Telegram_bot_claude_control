import { useEffect, useRef, useState } from 'react';
import { Choice, formatWhen, Row, Screen, Section, Segmented, Spark, useLinkState } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { useNever } from '../overview/useNever.ts';
import { Failed, Held, isShut, Strip, useHas, useNet, useQuery } from './common.tsx';
import css from './net.module.css';
import type { Device, History, Use } from './types.ts';
import { amount, kindWord, rate } from './words.ts';

/** The record counts the ports of the hardware only (contracts 10.3, `net.history`): no tunnel of a VPN. */
const COUNTED = ['wifi', 'ethernet', 'gsm'];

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
  const { data, error, stale, again } = useNet();
  const { state, lastSeen } = useLinkState();
  const gone = state === 'offline';
  const seen = useSeen(data?.devices);
  const has = useHas();
  const never = useNever();
  const ports = data?.devices.filter((d) => d.state.startsWith('connected')) ?? [];
  const counted = data?.devices.filter((d) => COUNTED.includes(d.type)).map((d) => d.iface) ?? [];
  // One reading is a dot at the edge, not a course yet.
  const drawn = (iface: string) => (seen.get(iface)?.rx.length ?? 0) > 2;
  return (
    <Screen title="Usage">
      {!data && <Unread error={error} again={again} />}
      {data && <Silent />}
      {data && <div className={css.failed}><Failed error={error} again={again} stale={stale} /></div>}
      {data && <Strip />}
      {data && (
        <Section title={gone && lastSeen ? `At ${formatWhen(lastSeen / 1000)}` : 'Now'} note={ports.some((d) => drawn(d.iface)) ? 'Each line shows the last minute: solid is down, dashed is up.' : undefined}>
          {ports.map((d) => (
            <div key={d.iface}>
              <Row title={d.connection ?? d.iface} note={`${kindWord(d.type)} · down ${rate(d.rx_bps)}, up ${rate(d.tx_bps)}`} />
              {drawn(d.iface) && <div className={css.spark}><Spark label={`Last minute of ${d.iface}`} values={seen.get(d.iface)!.rx} second={seen.get(d.iface)!.tx} /></div>}
            </div>
          ))}
          {!ports.length && <p className={css.pad}>No port is connected.</p>}
        </Section>
      )}
      {(data || !(never || isShut(error))) && <Programs />}
      {has('net.history') && counted.length > 0 && <Held><Past ports={counted} /></Held>}
    </Screen>
  );
}

function Programs() {
  const { data, error, again } = useAsked<Use>('netuse');
  const line = (up: number, down: number) => `down ${rate(down)}, up ${rate(up)}`;
  const apps = data?.apps.filter((a) => a.kind !== 'container') ?? [];
  const boxes = data?.apps.filter((a) => a.kind === 'container') ?? [];
  return (
    <>
      <div className={css.block}>
        <Section title="By program" note="Programs: TCP only. Connections that stay on this PC are not counted.">
          {!data && <Unread error={error} again={again} part />}
          {data && <Failed error={error} again={again} />}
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
        {!data && <Unread error={error} again={reload} part />}
        {data && <Failed error={error} again={reload} />}
        {rows.map((row) => <Row key={row.start} title={label(row.start)} note={`down ${amount(row.rx)}, up ${amount(row.tx)}`} />)}
        {data && !rows.length && <p className={css.pad}>Nothing is counted yet.</p>}
      </Section>
    </div>
  );
}

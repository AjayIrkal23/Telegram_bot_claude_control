import { useEffect, useRef, useState } from 'react';
import { Button, Row, Section, Toggle, useAct } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { DnsSheet, IpSheet, MacSheet } from './AddressSheets.tsx';
import { Reachable } from './CablePage.tsx';
import { Failed, NetPage, useHas, useUntil } from './common.tsx';
import { HostsCard } from './HostsCard.tsx';
import css from './net.module.css';
import type { Device, Net, Saved, SavedList } from './types.ts';
import { address4, address6, hardware } from './words.ts';

export function AddressesPage() {
  return <NetPage title="Addresses and DNS" nm>{(net) => <Addresses net={net} />}</NetPage>;
}

function Addresses({ net }: { net: Net }) {
  const { data, error, again } = useAsked<SavedList>('net_saved');
  const has = useHas();
  if (!data) return <Unread error={error} again={again} part />;
  const rows = data.rows.filter((row) => row.type === 'wifi' || row.type === 'ethernet').sort((a, b) => Number(b.active) - Number(a.active));
  return (
    <>
      <Failed error={error} again={again} />
      <Reachable net={net} />
      {rows.filter((row) => row.active).map((row) => <Connection key={row.uuid} row={row} device={net.devices.find((d) => d.uuid === row.uuid)} />)}
      <Others rows={rows.filter((row) => !row.active)} />
      {has('net.hosts.set') && <div className={css.block}><HostsCard hosts={data.hosts} more={data.hosts_more} /></div>}
    </>
  );
}

function Others({ rows }: { rows: Saved[] }) {
  const [picked, setPicked] = useState<string | null>(null);
  const found = rows.find((row) => row.uuid === picked);
  // What it opens stands below the list, on a phone also below the edge of the screen.
  const detail = useRef<HTMLDivElement>(null);
  useEffect(() => { detail.current?.scrollIntoView?.({ block: 'nearest' }); }, [picked]);
  if (!rows.length) return null;
  return (
    <div className={css.block}>
      <Section title="Other saved connections">
        {rows.map((row) => (
          <Row key={row.uuid} title={row.name} selected={row.uuid === picked}
            note={row.ipv4.method === 'manual' ? `Manual · ${row.ipv4.address ?? '—'}` : address4(row.ipv4.method)}
            onClick={() => setPicked(picked === row.uuid ? null : row.uuid)} />
        ))}
      </Section>
      {found && <div ref={detail}><Connection key={found.uuid} row={found} /></div>}
    </div>
  );
}

function Connection({ row, device }: { row: Saved; device?: Device }) {
  const act = useAct();
  const has = useHas();
  const [sheet, setSheet] = useState<'ip' | 'dns' | 'mac' | null>(null);
  const until = useUntil(row);
  const ipv6 = async (on: boolean) => {
    const method = on ? 'auto' : 'disabled';
    await act('net.ipv6.set', { uuid: row.uuid, method }, { vars: { name: row.name, method: on ? 'automatic' : 'off' } });
    await until((now) => (now.ipv6.method !== 'disabled') === on);
  };
  const address = device?.ip4 ?? (row.ipv4.address ? `${row.ipv4.address}/${row.ipv4.prefix}` : '—');
  const dns = device?.dns.length ? device.dns : row.ipv4.dns;
  const mac = device?.mac ?? hardware(row.mac);
  const close = () => setSheet(null);
  return (
    <div className={css.block}>
      <Section title={row.name}>
        <Row title="Address" note={`${address4(row.ipv4.method)} · ${address}`} end={has('net.ip.set') ? <Button label={`Change the address of ${row.name}`} onClick={() => setSheet('ip')}>Change</Button> : undefined} />
        <Row title="Gateway" note={device?.gateway ?? row.ipv4.gateway ?? '—'} />
        <Row title="DNS" note={dns.join(', ') || '—'} end={has('net.dns.set') ? <Button label={`Change the DNS servers of ${row.name}`} onClick={() => setSheet('dns')}>Change</Button> : undefined} />
        <Row title="IPv6" note={address6(row.ipv6.method, device?.ip6)}
          end={has('net.ipv6.set') ? <Toggle label={`IPv6 of ${row.name}`} checked={row.ipv6.method !== 'disabled'} onChange={ipv6} /> : undefined} />
        <Row title="Hardware address" note={mac.includes(':') ? <span className={css.mono}>{mac}</span> : mac}
          end={has('net.mac.set') ? <Button label={`Change the hardware address of ${row.name}`} onClick={() => setSheet('mac')}>Change</Button> : undefined} />
      </Section>
      {sheet === 'ip' && <IpSheet row={row} device={device} onClose={close} />}
      {sheet === 'dns' && <DnsSheet row={row} device={device} onClose={close} />}
      {sheet === 'mac' && <MacSheet row={row} device={device} onClose={close} />}
    </div>
  );
}

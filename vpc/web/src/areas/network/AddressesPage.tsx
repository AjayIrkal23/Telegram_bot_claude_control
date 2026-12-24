import { useState } from 'react';
import { Button, ErrorState, Loading, Row, Section, Toggle, useAct, useTopic } from '../../core/index.ts';
import { DnsSheet, IpSheet, MacSheet } from './AddressSheets.tsx';
import { Reachable } from './CablePage.tsx';
import { NetPage, useHas } from './common.tsx';
import { HostsCard } from './HostsCard.tsx';
import css from './net.module.css';
import type { Device, Net, Saved, SavedList } from './types.ts';

export function AddressesPage() {
  return <NetPage title="Addresses and DNS">{(net) => <Addresses net={net} />}</NetPage>;
}

function Addresses({ net }: { net: Net }) {
  const { data, error } = useTopic<SavedList>('net_saved');
  const has = useHas();
  if (!data) return error ? <ErrorState error={error} /> : <Loading />;
  const rows = data.rows.filter((row) => row.type === 'wifi' || row.type === 'ethernet').sort((a, b) => Number(b.active) - Number(a.active));
  return (
    <>
      <Reachable net={net} />
      {rows.filter((row) => row.active).map((row) => <Connection key={row.uuid} row={row} device={net.devices.find((d) => d.uuid === row.uuid)} />)}
      <Others rows={rows.filter((row) => !row.active)} />
      {has('net.hosts.set') && <div className={css.block}><HostsCard hosts={data.hosts} /></div>}
    </>
  );
}

function Others({ rows }: { rows: Saved[] }) {
  const [picked, setPicked] = useState<string | null>(null);
  const found = rows.find((row) => row.uuid === picked);
  if (!rows.length) return null;
  return (
    <div className={css.block}>
      <Section title="Other saved connections">
        {rows.map((row) => (
          <Row key={row.uuid} title={row.name} note={row.ipv4.method === 'manual' ? `Manual · ${row.ipv4.address ?? '—'}` : 'Automatic'}
            onClick={() => setPicked(picked === row.uuid ? null : row.uuid)} />
        ))}
      </Section>
      {found && <Connection row={found} />}
    </div>
  );
}

function Connection({ row, device }: { row: Saved; device?: Device }) {
  const act = useAct();
  const has = useHas();
  const [sheet, setSheet] = useState<'ip' | 'dns' | 'mac' | null>(null);
  const manual = row.ipv4.method === 'manual';
  const address = device?.ip4 ?? (row.ipv4.address ? `${row.ipv4.address}/${row.ipv4.prefix}` : '—');
  const dns = device?.dns.length ? device.dns : row.ipv4.dns;
  const close = () => setSheet(null);
  return (
    <div className={css.block}>
      <Section title={row.name}>
        <Row title="Address" note={`${manual ? 'Manual' : 'Automatic'} · ${address}`} end={has('net.ip.set') ? <Button label={`Change the address of ${row.name}`} onClick={() => setSheet('ip')}>Change</Button> : undefined} />
        <Row title="Gateway" note={device?.gateway ?? row.ipv4.gateway ?? '—'} />
        <Row title="DNS" note={dns.join(', ') || '—'} end={has('net.dns.set') ? <Button label={`Change the DNS servers of ${row.name}`} onClick={() => setSheet('dns')}>Change</Button> : undefined} />
        <Row title="IPv6" note={row.ipv6.method === 'disabled' ? 'Off' : device?.ip6 ?? 'Automatic'}
          end={has('net.ipv6.set') ? <Toggle label={`IPv6 of ${row.name}`} checked={row.ipv6.method !== 'disabled'} onChange={(on) => act('net.ipv6.set', { uuid: row.uuid, method: on ? 'auto' : 'disabled' }, { vars: { name: row.name } })} /> : undefined} />
        <Row title="Hardware address" note={device?.mac ?? (row.mac || 'Built in')} mono
          end={has('net.mac.set') ? <Button label={`Change the hardware address of ${row.name}`} onClick={() => setSheet('mac')}>Change</Button> : undefined} />
      </Section>
      {sheet === 'ip' && <IpSheet row={row} device={device} onClose={close} />}
      {sheet === 'dns' && <DnsSheet row={row} device={device} onClose={close} />}
      {sheet === 'mac' && <MacSheet row={row} device={device} onClose={close} />}
    </div>
  );
}

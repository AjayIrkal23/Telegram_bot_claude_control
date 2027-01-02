import { useState } from 'react';
import { Button, Segmented, Sheet, useAct, usePc } from '../../core/index.ts';
import { Field, Form } from './common.tsx';
import css from './net.module.css';
import type { Device, Saved } from './types.ts';

type Props = { row: Saved; device?: Device; onClose: () => void };

const servers = (text: string): string[] => text.split(/[\s,]+/).filter(Boolean);
const PART = '(25[0-5]|2[0-4]\\d|1?\\d?\\d)';
const IPV4 = new RegExp(`^(${PART}\\.){3}${PART}$`);

/** Four numbers of which one does not fit: that one is named. `shape` is what is said of anything else. */
function misfit(text: string, shape: string): string {
  const large = /^\d+(\.\d+){3}$/.test(text) && text.split('.').find((part) => Number(part) > 255);
  return large ? `${large} is too large: each number goes up to 255.` : shape;
}

/** What keeps an own address from being sent; null when it can be. The PC checks the rest, and says it itself. */
function wrong(address: string, prefix: string, gateway: string, dns: string[]): string | null {
  if (!IPV4.test(address)) return misfit(address, 'The address has four numbers, as 192.168.1.20.');
  if (!/^\d+$/.test(prefix) || Number(prefix) < 8 || Number(prefix) > 32) return 'The prefix is a number from 8 to 32.';
  if (gateway && !IPV4.test(gateway)) return misfit(gateway, 'The gateway has four numbers, as 192.168.1.1, or stays empty.');
  if (dns.length > 3) return 'At most three DNS servers.';
  const other = dns.find((one) => !IPV4.test(one));
  return other === undefined ? null : misfit(other, 'DNS servers here are IPv4. The DNS page takes both kinds.');
}

/** The same for the servers of the DNS page, which takes IPv6 too. */
function wrongServers(dns: string[]): string | null {
  if (dns.length > 3) return 'At most three servers.';
  const other = dns.find((one) => !IPV4.test(one) && !(one.includes(':') && /^[\da-f:.]+$/i.test(one)));
  return other === undefined ? null : misfit(other, `"${other}" is not the address of a server.`);
}

/** The connection, whose name may be long: as a part of the title it took half of a phone's sheet, and with a keyboard the first field. */
const Whose = ({ row }: { row: Saved }) => <p className={css.whose}>{row.name}</p>;

/** Automatic or own address. The question names what is new, and the change goes back unless he keeps it. */
export function IpSheet({ row, device, onClose }: Props) {
  const act = useAct();
  const pc = usePc();
  const [mode, setMode] = useState<'auto' | 'manual'>(row.ipv4.method === 'manual' ? 'manual' : 'auto');
  const [address, setAddress] = useState(row.ipv4.address ?? device?.ip4?.split('/')[0] ?? '');
  const [prefix, setPrefix] = useState(String(row.ipv4.prefix ?? device?.ip4?.split('/')[1] ?? 24));
  const [gateway, setGateway] = useState(row.ipv4.gateway ?? (IPV4.test(device?.gateway ?? '') ? device!.gateway! : ''));      // a port without IPv4 has the gateway of IPv6
  const [dns, setDns] = useState((row.ipv4.dns.length ? row.ipv4.dns : device?.dns.filter((d) => d.includes('.')) ?? []).join(' '));
  const own = { address: address.trim(), prefix: prefix.trim(), gateway: gateway.trim(), dns: servers(dns) };
  const problem = mode === 'manual' ? wrong(own.address, own.prefix, own.gateway, own.dns) : null;
  const send = async () => {
    const args = mode === 'manual'
      ? { address: own.address, prefix: Number(own.prefix), ...(own.gateway ? { gateway: own.gateway } : {}), ...(own.dns.length ? { dns: own.dns } : {}) } : {};
    const note = mode === 'manual' ? ` New: ${own.address}/${own.prefix}.` : ' It gets its address by itself.';
    await act('net.ip.set', { uuid: row.uuid, method: mode, ...args }, { vars: { name: row.name, note } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title="Address" pc={pc.name}
      actions={(
        <>
          {/* Beside the button, where an open keyboard leaves it in view. */}
          {problem && <p className={`${css.note} ${css.whole}`}>{problem}</p>}
          <Button kind="primary" disabled={problem !== null} onClick={send}>Change</Button>
        </>
      )}>
      <Whose row={row} />
      <Segmented label="How the address comes" value={mode} onChange={setMode} options={[{ v: 'auto', label: 'Automatic' }, { v: 'manual', label: 'Manual' }]} />
      <Form onSend={send} disabled={problem !== null}>
        {mode === 'manual' && (
          <>
            <Field label="Address" value={address} onChange={setAddress} inputMode="decimal" />
            <Field label="Prefix (24 is 255.255.255.0)" value={prefix} onChange={setPrefix} inputMode="numeric" max={2} />
            <Field label="Gateway" value={gateway} onChange={setGateway} inputMode="decimal" />
            <Field label="DNS servers" value={dns} onChange={setDns} />
          </>
        )}
      </Form>
    </Sheet>
  );
}

export function DnsSheet({ row, device, onClose }: Props) {
  const act = useAct();
  const pc = usePc();
  const [auto, setAuto] = useState(row.ipv4.auto_dns && !row.ipv4.dns.length);
  const [dns, setDns] = useState((row.ipv4.dns.length ? row.ipv4.dns : device?.dns ?? []).slice(0, 3).join(' '));
  const own = servers(dns);
  const problem = wrongServers(own);
  const send = async () => {
    await act('net.dns.set', { uuid: row.uuid, auto, ...(auto ? {} : { dns: own }) }, { vars: { name: row.name } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title="DNS" pc={pc.name}>
      <Whose row={row} />
      <Segmented label="Where the servers come from" value={auto ? 'auto' : 'own'} onChange={(v) => setAuto(v === 'auto')} options={[{ v: 'auto', label: 'Automatic' }, { v: 'own', label: 'Own servers' }]} />
      <Form onSend={send} send="Change" disabled={!auto && (!own.length || problem !== null)}>
        {!auto && <Field label="Up to three servers" value={dns} onChange={setDns} />}
        {!auto && problem && <p className={css.note}>{problem}</p>}
      </Form>
    </Sheet>
  );
}

const MACS = [{ v: 'permanent', label: 'Built in' }, { v: 'stable', label: 'Stable' }, { v: 'random', label: 'Random' }, { v: 'own', label: 'Own' }] as const;
/** How the question before the change names them. */
const ASKED = { permanent: 'the built-in one', stable: 'a stable one', random: 'a random one' };

/** What vpc-root takes as an own hardware address (vpc/root/verbs/addresses.py); null when it can be sent. */
function wrongMac(text: string): string | null {
  if (!/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(text)) return 'The address has six pairs, as 02:1A:2B:3C:4D:5E.';
  if (/^.[13579bdf]/i.test(text)) return 'The second sign of the address is 0, 2, 4, 6, 8, A, C or E.';       // an odd one stands for a group
  return /^[0:]+$/.test(text) ? '00:00:00:00:00:00 is no address.' : null;
}

/** The hardware address the network sees. */
export function MacSheet({ row, device, onClose }: Props) {
  const act = useAct();
  const pc = usePc();
  const known = MACS.find((m) => m.v === row.mac);
  const [kind, setKind] = useState<(typeof MACS)[number]['v']>(known?.v ?? (row.mac ? 'own' : 'permanent'));
  const [own, setOwn] = useState(row.mac.includes(':') ? row.mac : device?.mac ?? '');
  const problem = kind === 'own' ? wrongMac(own.trim()) : null;
  const send = async () => {
    const mac = kind === 'own' ? own.trim() : kind;
    await act('net.mac.set', { uuid: row.uuid, mac }, { vars: { name: row.name, mac: kind === 'own' ? mac : ASKED[kind] } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title="Hardware address" pc={pc.name}>
      <Whose row={row} />
      <div className={css.four}>
        <Segmented label="Which address" value={kind} onChange={setKind} options={MACS.map(({ v, label }) => ({ v, label }))} />
      </div>
      <Form onSend={send} send="Change" disabled={problem !== null}>
        {kind === 'own' && <Field label="Address (AA:BB:CC:DD:EE:FF)" value={own} onChange={setOwn} max={17} />}
        {problem && <p className={css.note}>{problem}</p>}
      </Form>
    </Sheet>
  );
}

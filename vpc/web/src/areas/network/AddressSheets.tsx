import { useState } from 'react';
import { Button, Segmented, Sheet, useAct, usePc } from '../../core/index.ts';
import { Field, Form } from './common.tsx';
import type { Device, Saved } from './types.ts';

type Props = { row: Saved; device?: Device; onClose: () => void };

const servers = (text: string): string[] => text.split(/[\s,]+/).filter(Boolean).slice(0, 3);

/** Automatic or own address. The question names what is new, and the change goes back unless he keeps it. */
export function IpSheet({ row, device, onClose }: Props) {
  const act = useAct();
  const pc = usePc();
  const [mode, setMode] = useState<'auto' | 'manual'>(row.ipv4.method === 'manual' ? 'manual' : 'auto');
  const [address, setAddress] = useState(row.ipv4.address ?? device?.ip4?.split('/')[0] ?? '');
  const [prefix, setPrefix] = useState(String(row.ipv4.prefix ?? device?.ip4?.split('/')[1] ?? 24));
  const [gateway, setGateway] = useState(row.ipv4.gateway ?? device?.gateway ?? '');
  const [dns, setDns] = useState((row.ipv4.dns.length ? row.ipv4.dns : device?.dns.filter((d) => d.includes('.')) ?? []).join(' '));
  const ready = mode === 'auto' || (address.length > 6 && Number(prefix) >= 8 && Number(prefix) <= 32);
  const send = async () => {
    const own = mode === 'manual' ? { address, prefix: Number(prefix), ...(gateway ? { gateway } : {}), ...(servers(dns).length ? { dns: servers(dns) } : {}) } : {};
    await act('net.ip.set', { uuid: row.uuid, method: mode, ...own }, { vars: { name: row.name, note: mode === 'manual' ? ` New: ${address}/${prefix}.` : ' It gets its address by itself.' } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={`Address of ${row.name}`} pc={pc.name}
      actions={<Button kind="primary" disabled={!ready} onClick={send}>Change</Button>}>
      <Segmented label="How the address comes" value={mode} onChange={setMode} options={[{ v: 'auto', label: 'Automatic' }, { v: 'manual', label: 'Manual' }]} />
      <Form onSend={send} disabled={!ready}>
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
  const [dns, setDns] = useState((row.ipv4.dns.length ? row.ipv4.dns : device?.dns ?? []).join(' '));
  const send = async () => {
    await act('net.dns.set', { uuid: row.uuid, auto, ...(auto ? {} : { dns: servers(dns) }) }, { vars: { name: row.name } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={`DNS of ${row.name}`} pc={pc.name}>
      <Segmented label="Where the servers come from" value={auto ? 'auto' : 'own'} onChange={(v) => setAuto(v === 'auto')} options={[{ v: 'auto', label: 'Automatic' }, { v: 'own', label: 'Own servers' }]} />
      <Form onSend={send} send="Change" disabled={!auto && !servers(dns).length}>
        {!auto && <Field label="Up to three servers" value={dns} onChange={setDns} />}
      </Form>
    </Sheet>
  );
}

const MACS = [{ v: 'permanent', label: 'Built in' }, { v: 'stable', label: 'Stable' }, { v: 'random', label: 'Random' }, { v: 'own', label: 'Own' }] as const;

/** The hardware address the network sees. */
export function MacSheet({ row, device, onClose }: Props) {
  const act = useAct();
  const pc = usePc();
  const known = MACS.find((m) => m.v === row.mac);
  const [kind, setKind] = useState<(typeof MACS)[number]['v']>(known?.v ?? (row.mac ? 'own' : 'permanent'));
  const [own, setOwn] = useState(row.mac.includes(':') ? row.mac : device?.mac ?? '');
  const send = async () => {
    await act('net.mac.set', { uuid: row.uuid, mac: kind === 'own' ? own : kind }, { vars: { name: row.name } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={`Hardware address of ${row.name}`} pc={pc.name}>
      <Segmented label="Which address" value={kind} onChange={setKind} options={MACS.map(({ v, label }) => ({ v, label }))} />
      <Form onSend={send} send="Change" disabled={kind === 'own' && !/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(own)}>
        {kind === 'own' && <Field label="Address (AA:BB:CC:DD:EE:FF)" value={own} onChange={setOwn} max={17} />}
      </Form>
    </Sheet>
  );
}

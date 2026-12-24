import { useRef, useState } from 'react';
import { Button, ErrorState, Loading, Row, Section, Sheet, Toggle, useAct, usePc, useSession, useTopic } from '../../core/index.ts';
import { Field, Form, NetPage, useHas } from './common.tsx';
import css from './net.module.css';
import type { Net, SavedList } from './types.ts';

export function VpnPage() {
  return <NetPage title="VPN">{(net) => <Vpn net={net} />}</NetPage>;
}

const b64u = (bytes: ArrayBuffer): string =>
  btoa(Array.from(new Uint8Array(bytes), (b) => String.fromCharCode(b)).join('')).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');

function Vpn({ net }: { net: Net }) {
  const act = useAct();
  const pc = usePc();
  const { caps } = useSession();
  const has = useHas();
  const { data, error } = useTopic<SavedList>('net_saved');
  const rows = data?.rows.filter((row) => row.type === 'vpn' || row.type === 'wireguard') ?? [];
  return (
    <>
      {Boolean(caps.warp) && has('net.warp') && (
        <Section>
          <Row title="Cloudflare WARP" note={net.warp ?? 'not known'}
            end={<Toggle label="Cloudflare WARP" checked={net.warp === 'connected'} onChange={(on) => act('net.warp', { on })} />} />
        </Section>
      )}
      <div className={Boolean(caps.warp) ? css.block : undefined}>
        {!data && (error ? <ErrorState error={error} /> : <Loading />)}
        {data && (
          <Section title="Profiles">
            {rows.map((row) => (
              <Row key={row.uuid} title={row.name} note={[row.type === 'wireguard' ? 'WireGuard' : 'VPN', row.active ? 'connected' : 'off'].join(' · ')}
                end={(
                  <>
                    {has('net.vpn.up') && <Toggle label={`VPN ${row.name}`} checked={row.active}
                      onChange={(on) => act(on ? 'net.vpn.up' : 'net.vpn.down', { uuid: row.uuid }, { vars: { name: row.name } })} />}
                    {!row.active && has('net.vpn.delete') && <Button kind="plain" label={`Delete ${row.name}`} onClick={() => act('net.vpn.delete', { uuid: row.uuid }, { vars: { name: row.name } })}>Delete</Button>}
                  </>
                )} />
            ))}
            {!rows.length && <p className={css.pad}>{pc.name} has no VPN. Add one from its file.</p>}
          </Section>
        )}
      </div>
      {has('net.vpn.import') && <Import />}
    </>
  );
}

/** A WireGuard or OpenVPN file of this device. It goes to the PC sealed, and the new profile comes up only when he says. */
function Import() {
  const act = useAct();
  const pc = usePc();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState('');
  const kind = file?.name.endsWith('.ovpn') ? 'openvpn' : 'wireguard';
  const pick = (chosen: File | null) => {
    setFile(chosen);
    setName(chosen?.name.replace(/\.[^.]*$/, '').replace(/[^A-Za-z0-9._-]/g, '-').slice(0, 15) ?? '');
  };
  const send = async () => {
    await act('net.vpn.import', { kind, name }, { secret: { file: b64u(await file!.arrayBuffer()) } });
    setFile(null);
  };
  return (
    <div className={css.block}>
      <div className={css.buttons}>
        <Button onClick={() => input.current?.click()}>Add a VPN from a file</Button>
        <input ref={input} type="file" accept=".conf,.ovpn" hidden aria-label="VPN file" onChange={(event) => { pick(event.target.files?.[0] ?? null); event.target.value = ''; }} />
      </div>
      {file && (
        <Sheet open onClose={() => setFile(null)} title={file.name} pc={pc.name}>
          <p className={css.note}>{kind === 'openvpn' ? 'OpenVPN' : 'WireGuard'} file of {file.size} bytes.</p>
          <Form onSend={send} send="Add" disabled={!name || file.size === 0 || file.size > 256 * 1024}>
            <Field label="Name" value={name} onChange={setName} max={kind === 'wireguard' ? 15 : 32} />
          </Form>
        </Sheet>
      )}
    </div>
  );
}

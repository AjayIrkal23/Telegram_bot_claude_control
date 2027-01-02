import { useRef, useState } from 'react';
import { Button, Sheet, useAct, usePc } from '../../core/index.ts';
import { Field, Form } from './common.tsx';
import css from './net.module.css';

const MOST = 256 * 1024;
/** The names that the PC takes (vpc/root/verbs/putback.py). */
const NAME = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$/;

const b64u = (bytes: ArrayBuffer): string =>
  btoa(Array.from(new Uint8Array(bytes), (b) => String.fromCharCode(b)).join('')).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');

const suggest = (file: string): string => file.replace(/\.[^.]*$/, '').replace(/[^A-Za-z0-9._-]+/g, '-').replace(/^[^A-Za-z0-9]+/, '').slice(0, 15).replace(/[^A-Za-z0-9]+$/, '');

type Kind = 'wireguard' | 'openvpn';
/** `lost`: the device cannot read it, for example because it lies in a cloud that does not answer. */
type Picked = { file: File; kind: Kind | null; lost?: boolean };

/** A .conf can be either: WireGuard's has a part [Interface]. */
const kindOf = async (file: File): Promise<Kind> =>
  !file.name.toLowerCase().endsWith('.ovpn') && /^\s*\[Interface\]/im.test(new TextDecoder().decode(await file.arrayBuffer())) ? 'wireguard' : 'openvpn';

/** A WireGuard or OpenVPN file of this device. It goes to the PC sealed, and the new profile comes up only when he says. */
export function VpnImport() {
  const act = useAct();
  const pc = usePc();
  const input = useRef<HTMLInputElement>(null);
  const [picked, setPicked] = useState<Picked | null>(null);
  const [name, setName] = useState('');
  const file = picked?.file;
  const kind = picked?.kind;
  const no = file && (file.size === 0 ? 'The file is empty.' : file.size > MOST ? 'The file is larger than 256 KB, so it is no VPN file.'
    : picked.lost ? 'This device cannot read that file. Choose it again.' : null);
  const longest = kind === 'wireguard' ? 15 : 32;
  const named = NAME.test(name) && name.length <= longest;
  const pick = async (chosen: File | null) => {
    if (!chosen) return;
    setName(suggest(chosen.name));
    setPicked({ file: chosen, kind: null });
    if (chosen.size > MOST) return;
    const read = await kindOf(chosen).then((found) => ({ kind: found }), () => ({ kind: null, lost: true }));
    setPicked((now) => (now?.file === chosen ? { file: chosen, ...read } : now));
  };
  const send = async () => {
    if (!file) return;
    // He may press Add before the file has been read, and between the two the file may go away.
    const read = await Promise.all([kind ?? kindOf(file), file.arrayBuffer()]).catch(() => null);
    if (!read) {
      setPicked({ file, kind: null, lost: true });
      return;
    }
    await act('net.vpn.import', { kind: read[0], name }, { secret: { file: b64u(read[1]) } });
    setPicked(null);
  };
  return (
    <div className={css.block}>
      <div className={css.buttons}>
        <Button onClick={() => input.current?.click()}>Add a VPN from a file</Button>
        <input ref={input} type="file" accept=".conf,.ovpn" hidden aria-label="VPN file" onChange={(event) => { void pick(event.target.files?.[0] ?? null); event.target.value = ''; }} />
      </div>
      {file && (
        <Sheet open onClose={() => setPicked(null)} title={file.name} pc={pc.name}>
          {no ? <p className={css.wrong}>{no}</p>
            : <p className={css.note}>{kind === 'openvpn' ? 'OpenVPN' : kind === 'wireguard' ? 'WireGuard' : 'VPN'} file of {file.size} bytes.</p>}
          {picked.lost && <div className={css.buttons}><Button onClick={() => input.current?.click()}>Choose the file again</Button></div>}
          <Form onSend={send} send="Add" disabled={Boolean(no) || !named}>
            <Field label="Name" value={name} onChange={setName} max={longest} />
          </Form>
          {!named && <p className={css.note}>Up to {longest} letters, digits, dots, - and _, beginning with a letter or a digit.</p>}
        </Sheet>
      )}
    </div>
  );
}

import { useState } from 'react';
import { Sheet, useAct, usePc } from '../../core/index.ts';
import { Field, Form } from './common.tsx';
import css from './net.module.css';

const b64u = (text: string): string =>
  btoa(String.fromCharCode(...new TextEncoder().encode(text))).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');

/** A new network: its password, and for a hidden one its name. The password goes sealed to the PC and is kept nowhere here. */
export function JoinSheet({ ssid, b64, open, onClose }: { ssid?: string; b64?: string; open: boolean; onClose: () => void }) {
  const act = useAct();
  const pc = usePc();
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const hidden = ssid === undefined;
  const ready = (hidden ? name.length > 0 : true) && (password.length >= 8 || (hidden && !password));
  const join = async () => {
    await act('net.wifi.join', { ssid: b64 ?? b64u(name), hidden }, { vars: { name: ssid ?? name }, secret: password ? { password } : undefined });
    setPassword('');
    onClose();
  };
  return (
    <Sheet open={open} onClose={onClose} title={ssid ?? 'Hidden network'} pc={pc.name}>
      <Form onSend={join} send="Join" disabled={!ready}>
        {hidden && <Field label="Name of the network" value={name} onChange={setName} max={32} />}
        <Field label="Password" type="password" value={password} onChange={setPassword} max={64} />
      </Form>
      {password && password.length < 8 && <p className={css.note}>A Wi-Fi password has at least 8 characters.</p>}
    </Sheet>
  );
}

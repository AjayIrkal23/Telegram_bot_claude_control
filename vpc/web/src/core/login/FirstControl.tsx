/**
 * The first control of a browser that signed in with the password (contracts 25.4): his phone says yes once, or a code
 * from the PC. It goes over a second socket with the same key, so that the browser keeps its place there.
 */
import { useEffect, useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { cleanCode, CODE_LENGTH } from '../lib/bytes.ts';
import { asVpcError } from '../net/error.ts';
import box from '../pages/connect.module.css';
import { ByNumber } from '../pages/ByNumber.tsx';
import { useLinkState } from '../state/hooks.ts';
import { present } from '../state/overlays.ts';
import { useSystem } from '../system.ts';
import { deviceName } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import { NO_CODE, takeCode } from './codeText.ts';

/** Opens the sheet, once however many ask; true when the browser has control afterwards. */
export function requestControl(link: Link): Promise<boolean> {
  return present<boolean>((done) => <First link={link} done={done} />, `control ${link.pc.name}`);
}

function First({ link, done }: { link: Link; done: (has: boolean) => void }) {
  const { control, number } = useLinkState(link.pc.name);
  const [byCode, setByCode] = useState(false);
  const [open, setOpen] = useState(true);
  const close = (has: boolean) => {
    if (!has) link.cancelNumber();
    setOpen(false);
    done(has);
  };
  useEffect(() => { if (control) close(true); }, [control]);
  return (
    <Sheet open={open} onClose={() => close(false)} title="Confirm this browser" pc={link.pc.name}>
      <div className={box.form}>
        <p>First time on this browser. Confirm it on your phone, once.</p>
        {byCode ? <ByCode link={link} /> : <ByNumber link={link} ask={number} signedIn onBack={() => setByCode(true)} />}
      </div>
    </Sheet>
  );
}

function ByCode({ link }: { link: Link }) {
  const system = useSystem(link.pc.name);
  const [code, setCode] = useState('');
  const [says, setSays] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const whole = cleanCode(code).length === CODE_LENGTH;
  const send = async () => {
    setBusy(true);
    setSays(null);
    try {
      await link.pair(cleanCode(code), deviceName());
    } catch (error) {
      setSays(asVpcError(error).msg || 'That code is wrong or over.');
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className={box.form} onSubmit={(event) => { event.preventDefault(); if (whole && !busy) void send(); }}>
      <p className={box.how}>No phone? Enter a code from the PC: <code>{system.pair}</code></p>
      <textarea value={code} rows={2} aria-label="Pairing code" autoComplete="off" autoCapitalize="characters" spellCheck={false}
        onChange={(event) => {
          const next = takeCode(event.target.value, code);
          if (next !== null) setCode(next);
          setSays((was) => (next === null ? NO_CODE : was === NO_CODE ? null : was));
        }} />
      {says && <p className={box.error} role="alert">{says}</p>}
      <Button submit kind="primary" wide busy={busy} disabled={!whole}>Connect</Button>
    </form>
  );
}

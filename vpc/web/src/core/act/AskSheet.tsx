import { useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import type { Link } from '../types/link.ts';
import type { Ask } from '../types/wire.ts';
import css from './ask.module.css';
import { runAct } from './runAct.tsx';

/** A question that the PC asks by itself, on whatever page is on view: today Bluetooth pairing (contracts 10.3, `bt.answer`). */
export function AskSheet({ link, ask }: { link: Link; ask: Ask }) {
  const [value, setValue] = useState('');
  const answer = (ok: boolean) => {
    link.answered(ask.id);
    void runAct(link, 'bt.answer', { ask: ask.id, ok, ...(ok && value ? { value } : {}) }).catch(() => {});
  };
  const typed = ask.kind === 'pin' || ask.kind === 'passkey';
  const name = ask.name || ask.device;
  const lead = {
    confirm: 'Does the device show the same number?',
    authorize: 'It asks to connect. Allow it?',
    pin: 'Type the PIN of the device. Many use 0000 or 1234.',
    passkey: 'Type the number that the device shows.',
    show: 'Type this number on the device, then press Enter there.',
    done: '',
  }[ask.kind];
  const buttons = ask.kind === 'show'
    ? <Button onClick={() => answer(false)}>Cancel</Button>
    : (
      <>
        <Button autoFocus={!typed} onClick={() => answer(false)}>{typed ? 'Cancel' : 'No'}</Button>
        <Button kind="primary" disabled={typed && !value} onClick={() => answer(true)}>{typed ? 'Pair' : 'Yes'}</Button>
      </>
    );
  return (
    <Sheet open onClose={() => answer(false)} title={name} pc={link.pc.name} actions={buttons}>
      <p>{lead}</p>
      {ask.value && <p className={css.number}>{ask.value}</p>}
      {typed && (
        <form onSubmit={(event) => { event.preventDefault(); if (value) answer(true); }}>
          <input className={css.field} value={value} aria-label={ask.kind === 'pin' ? 'PIN of the device' : 'Number on the device'} data-autofocus
            onChange={(event) => setValue(event.target.value.slice(0, 16))} inputMode="numeric" autoComplete="off" />
        </form>
      )}
    </Sheet>
  );
}

import { useState } from 'react';
import { Button, HoldButton } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { NewPin } from '../pin/NewPin.tsx';
import { ProofSheet } from '../pin/ProofSheet.tsx';
import type { Bytes } from '../lib/bytes.ts';
import { cancelled, type VpcError } from '../net/error.ts';
import { present } from '../state/overlays.ts';
import { at, tg } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { Proof } from '../types/wire.ts';
import css from './ask.module.css';

export type Question = { title: string; text: string; lines?: string[] };

const POPUP_CHARS = 256;

/** `ask: tap`: Telegram's own popup, or a dialog like it. Its answer is good for nothing that needs a proof. No `pc`: it is about all. */
export function askTap(pc: Pc | null, question: Question): Promise<boolean> {
  const inPage = () => present<boolean>((done) => <Tap pc={pc} question={question} done={done} />);
  if (!at('6.2') || question.text.length > POPUP_CHARS || question.lines?.length) return inPage();
  return new Promise<boolean>((resolve) => tg!.showPopup(
    { title: pc?.name ?? question.title, message: question.text, buttons: [{ id: 'yes', type: 'default', text: 'Yes' }, { type: 'cancel' }] },
    (id) => resolve(id === 'yes'))).catch(inPage);                 // it throws while another popup is open
}

/** A sheet that the core opened closes itself and answers. */
function useClosing<T>(done: (value: T) => void): [boolean, (value: T) => void] {
  const [open, setOpen] = useState(true);
  return [open, (value) => { setOpen(false); done(value); }];
}

function Tap({ pc, question, done }: { pc: Pc | null; question: Question; done: (yes: boolean) => void }) {
  const [open, close] = useClosing(done);
  return (
    <Sheet open={open} onClose={() => close(false)} title={question.title} pc={pc?.name}
      actions={<><Button autoFocus onClick={() => close(false)}>Cancel</Button><Button kind="primary" onClick={() => close(true)}>Yes</Button></>}>
      <p>{question.text}</p>
      <Lines lines={question.lines} />
    </Sheet>
  );
}

/** `ask: hold`: which PC, what happens, what goes, and a button that has to be held. */
export function askHold(pc: Pc, question: Question): Promise<boolean> {
  return present((done) => <Hold pc={pc} question={question} done={done} />);
}

function Hold({ pc, question, done }: { pc: Pc; question: Question; done: (yes: boolean) => void }) {
  const [open, close] = useClosing(done);
  return (
    <Sheet open={open} onClose={() => close(false)} title={question.title} pc={pc.name} danger>
      <p className={css.text}>{question.text}</p>
      <Lines lines={question.lines} />
      <div className={css.hold}>
        <HoldButton word={pc.name} onHold={() => close(true)}>Hold to confirm</HoldButton>
        <Button wide autoFocus onClick={() => close(false)}>Cancel</Button>
      </div>
    </Sheet>
  );
}

function Lines({ lines }: { lines?: string[] }) {
  if (!lines?.length) return null;
  return <ul className={css.lines}>{lines.map((line) => <li key={line}>{line}</li>)}</ul>;
}

/** The PIN, fingerprint or passkey for this one action. `send` is tried again after a wrong one; its answer is the result. */
export function askProof(link: Link, title: string, send: (proof: Proof) => Promise<any>): Promise<any> {
  return present<{ data?: any; error?: VpcError }>((done) => <Proving link={link} title={title} send={send} done={done} />)
    .then(({ data, error }) => { if (error) throw error; return data; });
}

function Proving({ link, title, send, done }: {
  link: Link; title: string; send: (proof: Proof) => Promise<any>; done: (end: { data?: any; error?: VpcError }) => void;
}) {
  const [open, close] = useClosing(done);
  return (
    <ProofSheet open={open} link={link} title={title} submit="Confirm" lead={`The PIN of ${link.pc.name}, for this one step`} eager
      onProof={async (proof) => { close({ data: await send(proof) }); }} onError={(error) => close({ error })} onClose={() => close({ error: cancelled() })} />
  );
}

/** A new PIN for a PC that has one; null when he changed his mind. */
export function askNewPin(pc: Pc): Promise<Bytes | null> {
  return present((done) => <Fresh pc={pc} done={done} />);
}

function Fresh({ pc, done }: { pc: Pc; done: (pin: Bytes | null) => void }) {
  const [open, close] = useClosing(done);
  return <Sheet open={open} onClose={() => close(null)} title="Change the PIN" pc={pc.name}><NewPin pc={pc.name} onDone={close} /></Sheet>;
}

/** What the PC does not do, with its reason. Never a bare code. */
export function showRefusal(pc: Pc, error: VpcError): Promise<void> {
  return present((done) => <Refused pc={pc} error={error} done={done} />);
}

function Refused({ pc, error, done }: { pc: Pc; error: VpcError; done: (value: void) => void }) {
  const [open, close] = useClosing(done);
  return (
    <Sheet open={open} onClose={() => close()} title={error.code === 'not_supported' ? `Not possible on ${pc.name}` : `${pc.name} refused`} pc={pc.name}
      actions={<Button kind="primary" autoFocus onClick={() => close()}>OK</Button>}>
      <p>{error.msg || error.extra.why || `${pc.name} gave no reason.`}</p>
    </Sheet>
  );
}

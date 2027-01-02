import { useRef, useState } from 'react';
import { Button, HoldButton } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { NewPin } from '../pin/NewPin.tsx';
import { ProofSheet, unparted } from '../pin/ProofSheet.tsx';
import type { Bytes } from '../lib/bytes.ts';
import { asVpcError, cancelled, type VpcError } from '../net/error.ts';
import { asks, present } from '../state/overlays.ts';
import { at, tg } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { Proof } from '../types/wire.ts';
import css from './ask.module.css';
import { holdText, type Question } from './texts.ts';

const POPUP = { title: 64, message: 256, button: 64 };          // what Telegram takes, in characters

/** `ask: tap`: Telegram's own popup, or a sheet. Its answer is good for nothing that needs a proof. No `pc`: it is about all. */
export function askTap(pc: Pc | null, question: Question): Promise<boolean> {
  const inPage = () => present<boolean>((done) => <Tap pc={pc} question={question} done={done} />);
  const { title, does, text, lines } = question;
  if (!at('6.2') || lines?.length || title.length > POPUP.title || text.length > POPUP.message || does.length > POPUP.button) return inPage();
  const closed = asks();
  return new Promise<boolean>((resolve) => tg!.showPopup(
    { ...(text ? { title, message: text } : { title: pc?.name, message: title }), buttons: [{ id: 'yes', type: 'default', text: does }, { type: 'cancel' }] },
    (id) => resolve(id === 'yes'))).finally(closed).catch(inPage);                // it throws while another popup is open
}

/** A sheet that the core opened closes itself and answers. */
function useClosing<T>(done: (value: T) => void): [boolean, (value: T) => void] {
  const [open, setOpen] = useState(true);
  return [open, (value) => { setOpen(false); done(value); }];
}

function Tap({ pc, question, done }: { pc: Pc | null; question: Question; done: (yes: boolean) => void }) {
  const [open, close] = useClosing(done);
  return (
    <Sheet open={open} onClose={() => close(false)} title={unparted(question.title)} pc={pc?.name} asks>
      <Told question={question} />
      <div className={css.answers}>
        <Button wide kind="primary" onClick={() => close(true)}><span data-answer>{question.does}</span></Button>
        <Button wide autoFocus onClick={() => close(false)}>Cancel</Button>
      </div>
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
    <Sheet open={open} onClose={() => close(false)} title={unparted(question.title)} pc={pc.name} asks>
      <Told question={question} />
      <div className={`${css.answers} ${css.held}`}>
        <HoldButton word={pc.name} onHold={() => close(true)}>{holdText(question.does)}</HoldButton>
        <Button wide autoFocus onClick={() => close(false)}>Cancel</Button>
      </div>
    </Sheet>
  );
}

/** What it costs, as rows, and what else there is to say. */
function Told({ question: { lines, text } }: { question: Question }) {
  return (
    <>
      {lines && lines.length > 0 && <ul className={css.lines}>{lines.map(({ name, note }) => <li key={`${name}${note}`}><b>{name}</b><span>{note}</span></li>)}</ul>}
      {text && <p className={css.text}>{text}</p>}
    </>
  );
}

/** The PIN, fingerprint or passkey for this one action, whose button says the deed as the question before it did. `send` is tried again after a wrong one; its answer is the result. */
export function askProof(link: Link, question: Question, send: (proof: Proof) => Promise<any>): Promise<any> {
  return present<{ data?: any; error?: VpcError }>((done, closed) => <Proving link={link} question={question} send={send} done={done} closed={closed} />)
    .then(({ data, error }) => { if (error) throw error; return data; });
}

function Proving({ link, question, send, done, closed }: {
  link: Link; question: Question; send: (proof: Proof) => Promise<any>; done: (end: { data?: any; error?: VpcError }) => void; closed: () => void;
}) {
  const [open, setOpen] = useState(true);
  const sending = useRef(false);
  const shown = useRef(true);
  const hide = () => { shown.current = false; setOpen(false); closed(); };
  const end = (how: { data?: any; error?: VpcError }) => { hide(); done(how); };
  const prove = async (proof: Proof) => {
    sending.current = true;
    try {
      end({ data: await send(proof) });
    } catch (error) {
      if (shown.current) throw error;                    // the sheet says it: a wrong PIN is typed again there
      end({ error: asVpcError(error) });
    } finally {
      sending.current = false;
    }
  };
  // What the PC does already cannot be taken back: the sheet goes, but what comes of it is still told.
  return (
    <ProofSheet open={open} link={link} title={question.title} submit={question.does} lead={`The PIN of ${link.pc.name}, for this one step`} eager
      onProof={prove} onError={(error) => end({ error })} onClose={() => (sending.current ? hide() : end({ error: cancelled() }))} />
  );
}

/** A new PIN for a PC that has one; null when he changed his mind. */
export function askNewPin(pc: Pc): Promise<Bytes | null> {
  return present((done) => <Fresh pc={pc} done={done} />);
}

function Fresh({ pc, done }: { pc: Pc; done: (pin: Bytes | null) => void }) {
  const [open, close] = useClosing(done);
  return <Sheet open={open} onClose={() => close(null)} title="Change the PIN" pc={pc.name}><NewPin pc={pc} onDone={close} /></Sheet>;
}

/** What the PC does not do, with its reason. Never a bare code. */
export function showRefusal(pc: Pc, error: VpcError): Promise<void> {
  return present((done) => <Refused pc={pc} error={error} done={done} />);
}

function Refused({ pc, error, done }: { pc: Pc; error: VpcError; done: (value: void) => void }) {
  const [open, close] = useClosing(done);
  return (
    <Sheet open={open} onClose={() => close()} title={unparted(error.code === 'not_supported' ? `Not possible on ${pc.name}` : `${pc.name} refused`)} pc={pc.name}
      actions={<Button kind="primary" autoFocus onClick={() => close()}>OK</Button>}>
      <p>{error.msg || error.extra.why || `${pc.name} gave no reason.`}</p>
    </Sheet>
  );
}

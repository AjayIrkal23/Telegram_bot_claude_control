/**
 * The page of a browser that is not in (ui-shell 4.4): name and password, a real form so that password managers work.
 * Before the login no word on it names him, and it names a PC only where the address does (`namedPc`).
 */
import { useId, useRef, useState, type FormEvent } from 'react';
import { Button } from '../kit/Button.tsx';
import { Logo } from '../kit/Logo.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { APP_NAME } from '../name.ts';
import { asVpcError, VpcError } from '../net/error.ts';
import box from '../pages/connect.module.css';
import { ConnectPage } from '../pages/Connect.tsx';
import { loadAgain } from '../shell/newBuild.ts';
import { findLink, getConfig } from '../state/app.ts';
import { signInEverywhere } from '../state/login.ts';
import { present } from '../state/overlays.ts';
import type { Link } from '../types/link.ts';
import type { Config } from '../types/pc.ts';
import css from './login.module.css';

/** An installed app is his own device; a tab may be anybody's. */
const installed = () => window.matchMedia?.('(display-mode: standalone)').matches ?? false;
const sharedPc = () => getConfig().pcs.find(({ name }) => name === getConfig().pc)?.shared ?? false;

/** The PC of this page, where its address says the name to everybody (pc-girni.…, as the certificate does); else null. */
function namedPc(): string | null {
  const { name, host } = findLink(getConfig().pc)!.pc;
  return host.startsWith(`pc-${name}.`) ? name : null;
}

export function LoginPage({ how }: { how: 'form' | 'other-pc' }) {
  const [other, setOther] = useState(false);
  const serving = findLink(getConfig().pc)!.pc;
  if (other) {
    return (
      <>
        <ConnectPage pc={serving} nameless />
        <div className={box.back}><Button kind="plain" onClick={() => setOther(false)}>Back</Button></div>
      </>
    );
  }
  return (
    <div className={box.page}>
      <div className={box.box}>
        <div className={box.head}>
          <p className={box.app}><Logo />{APP_NAME}</p>
          <h1>{namedPc() ? `Sign in to ${namedPc()}` : 'Sign in'}</h1>
        </div>
        {how === 'form' ? <Form /> : <Elsewhere />}
        <Button kind="plain" onClick={() => setOther(true)}>Another way in</Button>
      </div>
    </div>
  );
}

function Elsewhere() {
  const { home } = getConfig();
  return (
    <p className={css.note}>
      Others use {namedPc() ?? 'this PC'} too, so your password is not asked here. Sign in at <a href={`https://${home}/`}>{home}</a>, or connect
      with a code or a number.
    </p>
  );
}

/** From the unlock sheet of a browser that is connected already: the same form in a sheet (25.2). */
export const askSignIn = (link: Link): Promise<void> => present<void>((done) => <Asked link={link} done={done} />, 'sign in');

function Asked({ link, done }: { link: Link; done: () => void }) {
  const [open, setOpen] = useState(true);
  const close = () => { setOpen(false); done(); };
  return <Sheet open={open} onClose={close} title="Sign in" pc={link.pc.name}><Form known={link} onDone={close} /></Sheet>;
}

/** `known`: a browser that is connected keeps whose computer it is (25.2), so it is not asked. */
function Form({ known, onDone }: { known?: Link; onDone?: () => void }) {
  const name = useRef<HTMLInputElement>(null);
  const password = useRef<HTMLInputElement>(null);
  const code = useRef<HTMLInputElement>(null);
  const [shown, setShown] = useState(false);
  const [stay, setStay] = useState(known ? !known.get().guest : installed);
  const [busy, setBusy] = useState(false);
  const [says, setSays] = useState<VpcError | null>(null);
  const [coded, setCoded] = useState(false);       // once unknown places were shut, his code goes with each try
  const [empty, setEmpty] = useState<'name' | 'password' | null>(null);
  const id = useId();

  /** The sentence at an empty field, in place of the bubble of the browser; `required` stays for a screen reader. */
  const wants = (field: 'name' | 'password') => (empty === field ? { 'aria-invalid': true, 'aria-describedby': id } : {});
  const missing = (field: 'name' | 'password') => empty === field && <p id={id} className={css.reason} role="alert">Type your {field}.</p>;

  const send = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const bare = !name.current!.value ? 'name' : !password.current!.value ? 'password' : null;
    setEmpty(bare);
    if (bare) return (bare === 'name' ? name : password).current!.focus();
    const form = event.currentTarget;
    setBusy(true);
    setSays(null);
    try {
      await signInEverywhere(name.current!.value, password.current!.value, stay, code.current?.value.replace(/\s/g, '') || undefined);
      history.replaceState(history.state, '', window.location.href);      // password managers see that the form went
      await offerToSave(form, stay);
      onDone?.();
    } catch (error) {
      const refused = asVpcError(error);
      setSays(refused);
      if (refused.extra.why === 'day' || refused.extra.why === 'minutes') setCoded(true);
      void joinedMeanwhile();
    } finally {
      // Read once at the tap and then forgotten: it is never in the state of the page.
      if (password.current) password.current.value = '';
      setBusy(false);
    }
  };

  return (
    <form className={box.form} onSubmit={send} onInput={() => setEmpty(null)} noValidate>
      {sharedPc() && <p className={css.note}>Other people use this PC with your login and could read this password. Take one that you use nowhere else.</p>}
      {/* Above the fields: below them it pushes Sign in behind the keyboard of a small phone. */}
      {says && <p className={box.error} role="alert">{words(says)}</p>}
      <div className={css.field}>
        <label className={css.field}>Name
          <input ref={name} name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} readOnly={busy} required {...wants('name')} />
        </label>
        {missing('name')}
      </div>
      <div className={css.field}>
        <label className={css.field}>Password
          <span className={css.secret}>
            <input ref={password} type={shown ? 'text' : 'password'} name="password" autoComplete="current-password" readOnly={busy} required {...wants('password')} />
            <Button kind="plain" onClick={() => setShown(!shown)}>{shown ? 'Hide' : 'Show'}</Button>
          </span>
        </label>
        {missing('password')}
      </div>
      {coded && (
        <label className={css.field}>Code from your phone
          <input ref={code} inputMode="numeric" autoComplete="one-time-code" maxLength={9} readOnly={busy} />
        </label>
      )}
      {!known && (
        <label className={css.check}>
          <input type="checkbox" checked={stay} onChange={(event) => setStay(event.target.checked)} />
          Stay signed in on this device
        </label>
      )}
      <Button submit kind="primary" wide busy={busy}>Sign in</Button>
      {/* With a box to tick the line keeps its place, unseen: else the form moves under the finger. */}
      {(!stay || !known) && <p className={stay ? `${css.note} ${css.unsaid}` : css.note}>If this browser asks to save the password, say no.</p>}
      <p className={css.note}>Forgot it? Set a new one in the app inside Telegram: This app, Web login. Or at the PC: <code>sudo vpc login</code>.</p>
    </form>
  );
}

/** A page that was open before its PC joined one of his alone would keep a form that nobody accepts: it loads itself again. */
async function joinedMeanwhile(): Promise<void> {
  const fresh = await fetch('/config.json', { cache: 'no-store' }).then((answer) => answer.json() as Promise<Config>).catch(() => null);
  if (fresh?.home && !getConfig().home) loadAgain();
}

const words = (error: VpcError): string =>(error.code === 'offline' || error.code === 'timeout'
  ? 'No answer. Is the PC on?' : error.msg || 'That did not work.');

/** Only where he stays signed in: what is not to be kept is not offered for keeping either. */
async function offerToSave(form: HTMLFormElement, stay: boolean): Promise<void> {
  const Kept = (window as { PasswordCredential?: new (form: HTMLFormElement) => Credential }).PasswordCredential;
  if (!stay || !Kept || !navigator.credentials?.store) return;
  await navigator.credentials.store(new Kept(form)).catch(() => {});
}

import { IconFingerprint, IconKey } from '@tabler/icons-react';
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { askPasskey, makePasskey, passkeysWork } from '../lib/passkey.ts';
import { requestControl } from '../login/FirstControl.tsx';
import { askSignIn } from '../login/LoginPage.tsx';
import { asVpcError, cancelled, VpcError } from '../net/error.ts';
import { NewPin } from '../pin/NewPin.tsx';
import { ProofSheet } from '../pin/ProofSheet.tsx';
import { notSet } from '../pin/refused.ts';
import { mayOffer, noteOffer } from '../pwa/opening.ts';
import { getConfig } from '../state/app.ts';
import { keep } from '../state/keep.ts';
import { present, toast } from '../state/overlays.ts';
import { fingerprintName, fingerprintReady, saveFingerprint } from '../telegram/biometric.ts';
import { haptic } from '../telegram/haptic.ts';
import { inTelegram } from '../telegram/telegram.ts';
import type { Again, Link } from '../types/link.ts';
import type { Bytes } from '../lib/bytes.ts';

const AWAY_MS = 30_000;

/** Opens the unlock sheet of this PC, once however many ask. True when it is unlocked afterwards. */
export function requestUnlock(link: Link, how: 'asked' | 'locked' = 'asked'): Promise<boolean> {
  if (link.get().unlocked) return Promise.resolve(true);
  const { control, first } = link.get();
  // A browser that only signed in needs his yes on the phone before its first PIN (25.4), unless the PIN is that yes.
  if (!control && first !== 'pin') return requestControl(link).then((has) => (has ? requestUnlock(link, how) : false));
  return present<boolean>((done) => <UnlockSheet link={link} eager={how === 'asked'} done={done} />, `unlock ${link.pc.name}`);
}

/** `again`: the PIN that he has just typed. An offer without it, or too long after it, asks for the PIN. */
type Offer = { kind: 'bio' | 'passkey'; again?: Again };

function UnlockSheet({ link, eager, done }: { link: Link; eager: boolean; done: (unlocked: boolean) => void }) {
  const { pc } = link;
  const { pinSet, state, unlocked, loginOffered, lookUntil } = useSyncExternalStore(link.subscribe, link.get);
  // At the PC of the web login, a browser that does not look with the password yet may sign in with it (25.2).
  const signIn = !inTelegram && loginOffered && lookUntil === null && pc.name === getConfig().pc && !getConfig().home;
  const proving = useRef(false);
  const [shown, setShown] = useState(true);
  const [offer, setOffer] = useState<Offer | null>(null);
  const [renew, setRenew] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refused, setRefused] = useState<string | null>(null);
  const finish = (unlocked: boolean) => { setShown(false); done(unlocked); };
  const failed = (error: unknown) => { toast(asVpcError(error).msg || `${pc.name} did not unlock.`, 'warn', pc.name); finish(false); };
  // Another window of this device unlocked it, or the PC took this device off its list. A short gap in the connection ends nothing.
  // An offer does not outlast its unlock: after "Lock everything" it would lie over the locked page.
  useEffect(() => {
    if (state === 'unpaired' || (offer && !unlocked)) finish(false);
    else if (unlocked && !proving.current) finish(true);
  }, [state, unlocked, offer]);
  // What waits for this unlock must not begin by itself when the PC comes back an hour later.
  const here = state === 'ready' || state === 'locked';
  useEffect(() => {
    if (here) return undefined;
    const timer = window.setTimeout(() => { if (!proving.current) failed(new VpcError('offline', `${pc.name} is not connected.`)); }, AWAY_MS);
    return () => clearTimeout(timer);
  }, [here]);

  /** After a PIN: the quicker way for the next time, once, or again when the old token was worth nothing. */
  const offerNext = async (again?: Again) => {
    const { methods, ready, guest } = link.get();
    haptic('success');
    if (again && (renew || !methods.includes('bio')) && !declined(pc.name, 'bio') && await fingerprintReady()) setOffer({ kind: 'bio', again });
    else if (ready?.device.door === 'web' && !guest && mayOffer() && !methods.includes('passkey') && !declined(pc.name, 'passkey') && passkeysWork()) setOffer({ kind: 'passkey', again });
    else finish(true);
  };
  const setNewPin = async (pin: Bytes) => {
    proving.current = true;
    setBusy(true);
    try {
      const answer = await link.setPin(pin);
      toast(`${pc.name} has a PIN now.`, 'info', pc.name);
      await offerNext(answer.again);
    } catch (error) {
      const known = asVpcError(error);
      if (known.extra.pinStored) {          // the sheet turns into the one that unlocks
        toast(`The PIN of ${pc.name} is set. Unlock it with it.`, 'warn', pc.name);
        proving.current = false;
        return setBusy(false);
      }
      const not = notSet(pc.name, known);
      if (!not?.again) return failed(not ? new VpcError('refused', not.says) : error);
      proving.current = false;
      setRefused(not.says);                       // the sheet stays, with what he typed
      setBusy(false);
    }
  };

  if (offer) return <OfferSheet open={shown} link={link} offer={offer} onDone={() => finish(true)} />;
  if (!pinSet || busy) {                          // busy: it has one now, and nothing asks for it again
    return (
      <Sheet open={shown} onClose={() => finish(false)} title={`${pc.name} has no PIN yet. Set one now.`} pc={pc.name}>
        <NewPin pc={pc} busy={busy} refused={refused} onDone={(pin) => void setNewPin(pin)} />
      </Sheet>
    );
  }
  return (
    <ProofSheet open={shown && here} link={link} title={`Unlock ${pc.name}`} submit={`Unlock ${pc.name}`} eager={eager}
      lead={link.get().methods.includes('pin') ? `The PIN of ${pc.name}` : `Unlock ${pc.name} with your passkey`}
      also={signIn && <Button kind="plain" wide onClick={() => { finish(false); void askSignIn(link); }}>Sign in with name and password</Button>}
      onOldToken={() => setRenew(true)} onClose={() => finish(false)}
      onError={(error) => {
        if (error.extra.methods) toast(error.msg, 'warn', pc.name);        // this sheet shows the ways in that came with it
        else if (error.code !== 'need_pin_setup') failed(error);
      }}
      onProof={async (proof) => {
        const byPin = Boolean(proof.pin);
        proving.current = true;                    // until this one is through, its own end closes the sheet
        const answer = await link.unlock(proof, byPin).catch((error) => { proving.current = false; throw error; });
        if (answer.need === 'pin') { proving.current = false; return { more: true }; }
        if (byPin) void offerNext(answer.again);
        else { haptic('success'); finish(true); }
        return { bio: answer.bio };
      }} />
  );
}

function OfferSheet({ open, link, offer, onDone }: { open: boolean; link: Link; offer: Offer; onDone: () => void }) {
  const { pc } = link;
  const finger = offer.kind === 'bio';
  const [asks, setAsks] = useState(false);
  useEffect(noteOffer, []);
  const accept = async () => {
    if (!offer.again?.fresh()) { setAsks(true); return; }
    await switchOn(link, offer.kind, offer.again);
    onDone();
  };
  if (asks) return <PinOnce link={link} kind={offer.kind} done={onDone} />;
  return (
    <Sheet open={open} onClose={onDone} pc={pc.name}
      title={finger ? `Unlock with ${fingerprintName()} next time` : 'Use fingerprint or face here next time?'}
      actions={(
        <>
          <Button onClick={() => { decline(pc.name, offer.kind); onDone(); }}>Not now</Button>
          <Button kind="primary" icon={finger ? IconFingerprint : IconKey} autoFocus onClick={accept}>{finger ? 'Switch on' : 'Make a passkey'}</Button>
        </>
      )}>
      <p>
        {finger ? `${pc.name} then stays open for 4 hours at a time, and the PIN is asked for only now and then.`
          : 'This device checks it by itself. Nothing of your fingerprint or face is sent.'}
      </p>
    </Sheet>
  );
}

/** With the PIN that was just right. What goes wrong is said here. */
async function switchOn(link: Link, kind: Offer['kind'], again: Again): Promise<void> {
  try {
    await (kind === 'bio' ? enrolFinger(link, again.enrol) : addPasskey(link, again));
  } catch (error) {
    notOn(link, kind, error instanceof VpcError ? error.msg : '');       // what the browser or Telegram throws is for developers
  }
}
const notOn = (link: Link, kind: Offer['kind'], says: string) =>
  toast(says || (kind === 'bio' ? `The ${fingerprintName()} was not switched on.` : 'No passkey was made.'), 'warn', link.pc.name);

/** A password manager may have brought the passkey of this PC along: no second one is made then, and the PC takes the browser with the known one. */
async function addPasskey(link: Link, again: Again): Promise<void> {
  try {
    const made = await makePasskey(await link.passkeyOptions(), link.pc.name);
    await again.addPasskey(made).catch(async (error) => {
      if (again.fresh() || asVpcError(error).code !== 'bad_args') throw error;       // no new PIN changes that
      // The page sealed something else meanwhile (the push address, after an unlock), and the PC takes the newest seal only,
      // or the two minutes ended. That spent nothing at the PC: the same answer of the browser goes with a new seal.
      const newer = await pinAgain(link);
      if (!newer) throw cancelled();
      await newer.addPasskey(made);
    });
  } catch (error) {
    if ((error as Error).name !== 'InvalidStateError') throw error;
    await link.unlock({ passkey: await askPasskey(await link.passkeyOptions()) });
  }
  toast(`Next time your passkey unlocks ${link.pc.name}.`, 'info', link.pc.name);
}

/** From "This app" and after a connection by number: a passkey for this browser, or the fingerprint of this phone. Both need the PIN once more. */
export const offerPasskey = (link: Link): Promise<void> => present<void>((done) => <Offered link={link} offer={{ kind: 'passkey' }} done={done} />);

function Offered({ link, offer, done }: { link: Link; offer: Offer; done: (value: void) => void }) {
  const [open, setOpen] = useState(true);
  return <OfferSheet open={open} link={link} offer={offer} onDone={() => { setOpen(false); done(); }} />;
}

export const switchFingerprint = (link: Link): Promise<void> => present<void>((done) => <PinOnce link={link} kind="bio" done={done} />);

/** The PIN once more, for a new seal. Undefined when he closed the question, or it has said what went wrong. */
async function pinAgain(link: Link): Promise<Again | undefined> {
  let newer: Again | undefined;
  await present<void>((done) => <PinOnce link={link} kind="passkey" done={done} use={(again) => { newer = again; }} />);
  return newer;
}

type PinOnceProps = { link: Link; kind: Offer['kind']; done: (value: void) => void; use?: (again: Again) => unknown };

/** The PIN, checked by the PC before anything new is made on this device. `use`: what its seal is for. */
function PinOnce({ link, kind, done, use = (again) => switchOn(link, kind, again) }: PinOnceProps) {
  const { pc } = link;
  const finger = kind === 'bio';
  const [open, setOpen] = useState(true);
  const end = () => { setOpen(false); done(); };
  return (
    <ProofSheet open={open} link={link} title={`Unlock with ${finger ? fingerprintName() : 'a passkey'}`} lead={`The PIN of ${pc.name}, once`}
      submit={finger ? 'Switch on' : 'Confirm'} onClose={end} onError={(error) => { notOn(link, kind, error.msg); end(); }}
      onProof={async (proof) => {
        const { again } = await link.unlock(proof, true);
        if (!finger) setOpen(false);                 // now the browser asks, with a question of its own
        if (again) await use(again);
        end();
      }} />
  );
}

async function enrolFinger(link: Link, enrol: Again['enrol']): Promise<void> {
  const { name } = link.pc;
  if (await saveFingerprint(name, await enrol())) toast(`Next time your ${fingerprintName()} unlocks ${name}.`, 'info', name);
  else {
    toast(`This phone did not keep it. Telegram may not use the ${fingerprintName()} here.`, 'warn', name);
    await link.root('auth.bio.remove', {}).catch(() => {});       // a token that nobody holds is no use to anybody
  }
}

const key = (pc: string, kind: string) => `vpc.no-${kind}.${pc}`;
/** Said no once: it is not asked again after every PIN. "This app" has the switch. */
const declined = (pc: string, kind: string): boolean => keep.getItem(key(pc, kind)) === '1';
function decline(pc: string, kind: string): void {
  keep.setItem(key(pc, kind), '1');
}

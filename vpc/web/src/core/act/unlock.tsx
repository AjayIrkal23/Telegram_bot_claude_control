import { IconFingerprint, IconKey } from '@tabler/icons-react';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { makePasskey, passkeysWork } from '../lib/passkey.ts';
import { asVpcError } from '../net/error.ts';
import css from '../pin/pin.module.css';
import { NewPin } from '../pin/NewPin.tsx';
import { ProofSheet } from '../pin/ProofSheet.tsx';
import { mayOffer, noteOffer } from '../pwa/opening.ts';
import { present, toast } from '../state/overlays.ts';
import { fingerprintName, fingerprintReady, saveFingerprint } from '../telegram/biometric.ts';
import { haptic } from '../telegram/haptic.ts';
import type { Link } from '../types/link.ts';
import type { Bytes } from '../lib/bytes.ts';

/** Opens the unlock sheet of this PC, once however many ask. True when it is unlocked afterwards. */
export function requestUnlock(link: Link, how: 'asked' | 'locked' = 'asked'): Promise<boolean> {
  if (link.get().unlocked) return Promise.resolve(true);
  return present<boolean>((done) => <UnlockSheet link={link} eager={how === 'asked'} done={done} />, `unlock ${link.pc.name}`);
}

type Offer = { kind: 'bio'; enrol: () => Promise<string> } | { kind: 'passkey' };

function UnlockSheet({ link, eager, done }: { link: Link; eager: boolean; done: (unlocked: boolean) => void }) {
  const { pc } = link;
  const { pinSet, state } = useSyncExternalStore(link.subscribe, link.get);
  const [shown, setShown] = useState(true);
  const [offer, setOffer] = useState<Offer | null>(null);
  const [renew, setRenew] = useState(false);
  const [busy, setBusy] = useState(false);
  const finish = (unlocked: boolean) => { setShown(false); done(unlocked); };
  const failed = (error: unknown) => { toast(asVpcError(error).msg || `${pc.name} did not unlock.`, 'warn', pc.name); finish(false); };

  /** After a PIN: the quicker way for the next time, once, or again when the old token was worth nothing. */
  const offerNext = async (enrol?: () => Promise<string>) => {
    const { methods, ready, guest } = link.get();
    haptic('success');
    if (enrol && (renew || !methods.includes('bio')) && !declined(pc.name, 'bio') && await fingerprintReady()) setOffer({ kind: 'bio', enrol });
    else if (ready?.device.door === 'web' && !guest && mayOffer() && !methods.includes('passkey') && !declined(pc.name, 'passkey') && passkeysWork()) setOffer({ kind: 'passkey' });
    else finish(true);
  };
  const setNewPin = async (pin: Bytes) => {
    setBusy(true);
    try {
      const answer = await link.setPin(pin);
      toast(`${pc.name} has a PIN now.`, 'info', pc.name);
      await offerNext(answer.enrol);
    } catch (error) {
      failed(error);
    } finally {
      setBusy(false);
    }
  };

  if (offer) return <OfferSheet open={shown} link={link} offer={offer} onDone={() => finish(true)} />;
  if (!pinSet) {
    return (
      <Sheet open={shown} onClose={() => finish(false)} title={`${pc.name} has no PIN yet. Set one now.`} pc={pc.name}>
        <NewPin pc={pc.name} busy={busy} onDone={(pin) => void setNewPin(pin)} />
      </Sheet>
    );
  }
  return (
    <ProofSheet open={shown && (state === 'ready' || state === 'locked')} link={link} title={`Unlock ${pc.name}`} submit="Unlock" eager={eager}
      lead={link.get().methods.includes('pin') ? `The PIN of ${pc.name}` : `Unlock ${pc.name} with your passkey`}
      onOldToken={() => setRenew(true)} onClose={() => finish(false)} onError={(error) => { if (error.code !== 'need_pin_setup') failed(error); }}
      onProof={async (proof) => {
        const byPin = Boolean(proof.pin);
        const answer = await link.unlock(proof, byPin);
        if (answer.need === 'pin') return { more: true };
        if (byPin) void offerNext(answer.enrol);
        else { haptic('success'); finish(true); }
        return { bio: answer.bio };
      }} />
  );
}

function OfferSheet({ open, link, offer, onDone }: { open: boolean; link: Link; offer: Offer; onDone: () => void }) {
  const { pc } = link;
  const finger = offer.kind === 'bio';
  useEffect(noteOffer, []);
  const accept = async () => {
    try {
      if (offer.kind === 'bio') {
        await enrolFinger(link, offer.enrol);
      } else {
        await link.passkeyRegister(await makePasskey(await link.passkeyOptions(), pc.name));
        toast(`Next time your passkey unlocks ${pc.name}.`, 'info', pc.name);
      }
    } catch (error) {
      toast(asVpcError(error).code === 'failed' ? 'No passkey was made.' : asVpcError(error).msg, 'warn', pc.name);
    }
    onDone();
  };
  return (
    <Sheet open={open} onClose={onDone} pc={pc.name}
      title={finger ? `Unlock with ${fingerprintName()} next time` : 'Use fingerprint or face here next time?'}
      actions={(
        <>
          <Button onClick={() => { decline(pc.name, offer.kind); onDone(); }}>Not now</Button>
          <Button kind="primary" icon={finger ? IconFingerprint : IconKey} autoFocus onClick={accept}>{finger ? 'Switch on' : 'Make a passkey'}</Button>
        </>
      )}>
      <p className={css.lead}>
        {finger ? `${pc.name} then stays open for 4 hours at a time, and the PIN is asked for only now and then.`
          : 'This device checks it by itself. Nothing of your fingerprint or face is sent.'}
      </p>
    </Sheet>
  );
}

/** From "This app": a passkey for this browser, or the fingerprint of this phone, which needs the PIN once more. */
export const offerPasskey = (link: Link): Promise<void> => present<void>((done) => <Offered link={link} offer={{ kind: 'passkey' }} done={done} />);

function Offered({ link, offer, done }: { link: Link; offer: Offer; done: (value: void) => void }) {
  const [open, setOpen] = useState(true);
  return <OfferSheet open={open} link={link} offer={offer} onDone={() => { setOpen(false); done(); }} />;
}

export const switchFingerprint = (link: Link): Promise<void> => present<void>((done) => <Finger link={link} done={done} />);

function Finger({ link, done }: { link: Link; done: (value: void) => void }) {
  const { pc } = link;
  const [open, setOpen] = useState(true);
  const end = () => { setOpen(false); done(); };
  return (
    <ProofSheet open={open} link={link} title={`Unlock with ${fingerprintName()}`} lead={`The PIN of ${pc.name}, once`} submit="Switch on" onClose={end}
      onError={(error) => { toast(error.msg, 'warn', pc.name); end(); }}
      onProof={async (proof) => {
        const { enrol } = await link.unlock(proof, true);
        if (enrol) await enrolFinger(link, enrol);
        end();
      }} />
  );
}

async function enrolFinger(link: Link, enrol: () => Promise<string>): Promise<void> {
  const { name } = link.pc;
  if (await saveFingerprint(name, await enrol())) toast(`Next time your ${fingerprintName()} unlocks ${name}.`, 'info', name);
  else {
    toast(`This phone did not keep it. Telegram may not use the ${fingerprintName()} here.`, 'warn', name);
    await link.root('auth.bio.remove', {}).catch(() => {});       // a token that nobody holds is no use to anybody
  }
}

const key = (pc: string, kind: string) => `vpc.no-${kind}.${pc}`;
/** Said no once: it is not asked again after every PIN. "This app" has the switch. */
function declined(pc: string, kind: string): boolean {
  try { return localStorage.getItem(key(pc, kind)) === '1'; } catch { return false; }
}
function decline(pc: string, kind: string): void {
  try { localStorage.setItem(key(pc, kind), '1'); } catch { /* then it asks again */ }
}

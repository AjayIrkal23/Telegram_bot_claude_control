import { IconFaceId, IconFingerprint, IconKey } from '@tabler/icons-react';
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { formatTime } from '../lib/format.ts';
import { askPasskey } from '../lib/passkey.ts';
import { asVpcError, VpcError } from '../net/error.ts';
import { fingerprintName, fingerprintSaved, readFingerprint } from '../telegram/biometric.ts';
import { haptic } from '../telegram/haptic.ts';
import type { Link, LinkState } from '../types/link.ts';
import type { Proof } from '../types/wire.ts';
import css from './pin.module.css';
import { PinPad } from './PinPad.tsx';

const REASON = 128;          // what Telegram takes for the question above its finger prompt, in characters

/** A name in the question, as `ppl-backend`, is not broken at its hyphen. One too long for a line breaks still: the sheet parts those. */
export const unparted = (title: string) => title.replace(/\S+/g, (word) => (word.length < 25 ? word.replaceAll('-', '-\u2060') : word));

/** What a proof led to: `more` keeps the sheet open for the daily PIN; `bio` is the token that replaces the used one. */
export type Proved = { more?: boolean; bio?: string } | void;

export type ProofSheetProps = {
  open: boolean; link: Link; title: string; lead: string; submit: string;
  onProof: (proof: Proof) => Promise<Proved>;
  /** The PC answered, with something else than a wrong proof. */
  onError: (error: VpcError) => void;
  onClose: () => void;
  /** Asks for the finger as soon as the sheet is open. Not when the PC locked by itself: nobody asked for that. */
  eager?: boolean;
  /** Told that the token of this phone is worth nothing any more. */
  onOldToken?: () => void;
  /** Another way, below the ways to prove it. */
  also?: ReactNode;
};

/** PIN, fingerprint or passkey for one PC, for unlocking and for each action that proves itself. */
export function ProofSheet({ open, link, title, lead, submit, onProof, onError, onClose, eager, onOldToken, also }: ProofSheetProps) {
  const { methods } = useSyncExternalStore<LinkState>(link.subscribe, link.get);
  const { pc } = link;
  const [says, setSays] = useState<string | null>(null);
  const [wrong, setWrong] = useState(0);
  const [until, setUntil] = useState(0);
  const [busy, setBusy] = useState(false);
  const [finger, setFinger] = useState(false);
  const [pinOnly, setPinOnly] = useState(false);
  const passkey = methods.includes('passkey') && !pinOnly;
  // A browser that has a passkey is not let in by the PIN alone (contracts 6.2).
  const keypad = pinOnly || methods.includes('pin') || !methods.includes('passkey');

  const prove = async (proof: Proof, replace?: (next: string | null) => Promise<boolean>) => {
    setBusy(true);
    setSays(null);
    try {
      const answer = await onProof(proof);
      if (answer?.bio) await replace?.(answer.bio);
      if (answer?.more) { setPinOnly(true); setSays(null); }
    } catch (error) {
      const { code, msg, extra } = asVpcError(error);
      if (code === 'wrong_pin') {
        const left = extra.tries_left as number | undefined;
        haptic('error');
        setWrong((n) => n + 1);
        setSays(left === undefined ? 'Wrong PIN.' : `Wrong PIN. ${left} ${left === 1 ? 'try' : 'tries'} left.`);
      } else if (code === 'wrong_token') {
        setFinger(false);
        setSays(`Type the PIN once: this ${fingerprintName()} was not used here for a while.`);
        await replace?.(null);
        onOldToken?.();
      } else if (code === 'locked_out') {
        haptic('error');
        setUntil(extra.until ?? 0);
        setSays(extra.until ? `Too many wrong PINs. Try again at ${formatTime(extra.until)}.` : msg);
      } else if (code === 'need_pin') setPinOnly(true);
      else onError(asVpcError(error));
    } finally {
      setBusy(false);
    }
  };

  // The finger and the passkey are asked by the phone and the browser. He may have closed the sheet meanwhile: then they confirm nothing.
  const wanted = useRef(open);
  useLayoutEffect(() => { wanted.current = open; return () => { wanted.current = false; }; }, [open]);
  const withFinger = async () => {
    setSays(null);
    const found = await readFingerprint(pc.name, title.slice(0, REASON));
    if (found && wanted.current) await prove({ bio: found.token }, found.replace);
  };
  const withPasskey = async () => {
    setSays(null);
    try {
      const answer = await askPasskey(await link.passkeyOptions());
      if (wanted.current) await prove({ passkey: answer });
    } catch (error) {
      if (error instanceof VpcError) onError(error);
      else setSays('The passkey was not used. Try again.');
    }
  };

  const asked = useRef(false);
  useEffect(() => {
    if (!open || !methods.includes('bio')) return;
    void fingerprintSaved().then((saved) => {
      setFinger(saved);
      if (saved && eager && !asked.current) { asked.current = true; void withFinger(); }
    });
  // Looked up once for each opening.
  }, [open]);
  useEffect(() => {
    if (!until) return undefined;
    const timer = window.setTimeout(() => { setUntil(0); setSays(null); }, Math.max(0, until * 1000 - Date.now()));
    return () => clearTimeout(timer);
  }, [until]);

  const Finger = fingerprintName() === 'face' ? IconFaceId : IconFingerprint;
  return (
    <Sheet open={open} onClose={onClose} title={unparted(title)} pc={pc.name}>
      {pinOnly && methods.includes('passkey') ? <p className={css.lead}>One more step for today: your PIN</p>
        : <p className={submit === title ? 'vh' : css.lead}>{lead}</p>}
      {says && <p className={css.error} role="alert">{says}</p>}
      {keypad && (
        <PinPad submit={submit} busy={busy} disabled={until > 0} wrong={wrong} onSubmit={(pin) => void prove({ pin })} />
      )}
      <div className={css.other}>
        {finger && !pinOnly && <Button wide icon={Finger} disabled={busy || until > 0} onClick={withFinger}>Use {fingerprintName()}</Button>}
        {passkey && <Button wide kind={keypad ? 'soft' : 'primary'} icon={IconKey} busy={busy} autoFocus onClick={withPasskey}>Use passkey</Button>}
        {also}
      </div>
    </Sheet>
  );
}

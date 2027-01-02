import { useEffect, useRef, useState } from 'react';
import { Button } from '../kit/Button.tsx';
import type { Bytes } from '../lib/bytes.ts';
import { PinBuffer } from '../lib/pin.ts';
import { onVisible } from '../state/visible.ts';
import type { Pc } from '../types/pc.ts';
import { onForgetTyped } from './forget.ts';
import css from './pin.module.css';
import { PinPad } from './PinPad.tsx';

const KEPT_MS = 120_000;          // as long as `net/talk.ts` keeps its sealed copy

type Props = {
  pc: Pc; onDone: (pin: Bytes) => void; busy?: boolean;
  /** Given by a caller whose PC can say no (null until it does): the typed PIN then waits here to be sent again. */
  refused?: string | null;
};

/** A new PIN, typed twice. The first one waits in a buffer of its own, which is emptied when this goes away. */
export function NewPin({ pc, onDone, busy, refused }: Props) {
  const first = useRef<PinBuffer>(null as unknown as PinBuffer);
  first.current ??= new PinBuffer();
  const kept = useRef<Bytes | null>(null);
  const [again, setAgain] = useState(false);
  const [says, setSays] = useState<string | null>(null);
  const [wrong, setWrong] = useState(0);
  const [dropped, setDropped] = useState(false);
  const timer = useRef<number>(undefined);
  const forget = () => { window.clearTimeout(timer.current); first.current.clear(); kept.current?.fill(0); kept.current = null; };
  const drop = () => { if (kept.current) setDropped(true); forget(); setAgain(false); };
  useEffect(() => {
    // As the pad does with what is typed: the PIN that waits for another try does not outlast a hidden app.
    const unseen = onVisible((visible) => { if (!visible && kept.current) drop(); });
    const locked = onForgetTyped(drop);
    return () => { unseen(); locked(); forget(); };
  }, []);

  const check = (typed: PinBuffer): boolean => {
    if (!again) {
      const weak = typed.weakness();
      setSays(weak);
      if (weak) {
        typed.clear();
        setWrong((n) => n + 1);
      } else {
        first.current.takeOver(typed);
        setAgain(true);
      }
      return false;
    }
    if (typed.sameAs(first.current)) return true;
    typed.clear();
    first.current.clear();
    setAgain(false);
    setWrong((n) => n + 1);
    setSays('The two were not the same. Start again.');
    return false;
  };
  const done = (pin: Bytes) => {
    forget();
    setDropped(false);
    if (refused !== undefined) {
      kept.current = pin.slice();
      timer.current = window.setTimeout(drop, KEPT_MS);
    }
    onDone(pin);
  };
  if (refused && kept.current) {
    return (
      <div className={css.pad}>
        <p className={css.error} role="alert">{refused}</p>
        <Button kind="primary" wide busy={busy} onClick={() => onDone(kept.current!.slice())}>Set PIN</Button>
      </div>
    );
  }
  // The words of the refusal offer a "Set PIN" that is not there any more.
  const error = says ?? (!dropped ? refused : again || busy ? null : 'No PIN was set. Type it again.');
  return (
    <>
      {pc.shared && !again && <p className={css.lead}>Others use this PC with your login and could read this PIN. Take one that you use on no other PC.</p>}
      <p className={css.lead}>{again ? 'Type it once more.' : `A new PIN for ${pc.name}: 6 to 32 characters.`}</p>
      {error && <p className={css.error} role="alert">{error}</p>}
      <PinPad submit={again ? 'Set PIN' : 'Next'} check={check} onSubmit={done} wrong={wrong} busy={busy} />
    </>
  );
}

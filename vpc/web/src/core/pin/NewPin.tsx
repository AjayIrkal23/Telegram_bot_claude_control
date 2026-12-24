import { useEffect, useRef, useState } from 'react';
import type { Bytes } from '../lib/bytes.ts';
import { PinBuffer } from '../lib/pin.ts';
import css from './pin.module.css';
import { PinPad } from './PinPad.tsx';

/** A new PIN, typed twice. The first one waits in a buffer of its own, which is emptied when this goes away. */
export function NewPin({ pc, onDone, busy }: { pc: string; onDone: (pin: Bytes) => void; busy?: boolean }) {
  const first = useRef<PinBuffer>(null as unknown as PinBuffer);
  first.current ??= new PinBuffer();
  const [again, setAgain] = useState(false);
  const [says, setSays] = useState<string | null>(null);
  const [wrong, setWrong] = useState(0);
  useEffect(() => () => first.current.clear(), []);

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
  return (
    <>
      <p className={css.lead}>{again ? 'Type it once more.' : `A new PIN for ${pc}: 6 to 32 characters.`}</p>
      {says && <p className={css.error} role="alert">{says}</p>}
      <PinPad submit={again ? 'Set PIN' : 'Next'} check={check} onSubmit={(pin) => { first.current.clear(); onDone(pin); }} wrong={wrong} busy={busy} />
    </>
  );
}

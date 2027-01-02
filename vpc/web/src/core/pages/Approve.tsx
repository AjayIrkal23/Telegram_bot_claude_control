import { useState } from 'react';
import { requestUnlock } from '../act/unlock.tsx';
import { useAct } from '../act/useAct.ts';
import { Button } from '../kit/Button.tsx';
import { Screen } from '../kit/Screen.tsx';
import { useBusy } from '../kit/useBusy.ts';
import { asVpcError } from '../net/error.ts';
import { useLink, usePc } from '../state/hooks.ts';
import { back, currentPath } from '../state/nav.ts';
import { toast } from '../state/overlays.ts';
import css from './pages.module.css';

const DIGITS = 8;

/** On the phone: he types the number that the browser shows. Comparing and tapping would not be enough (security.md 2). */
export function Approve() {
  const pc = usePc();
  const act = useAct();
  const [digits, setDigits] = useState('');
  const [says, setSays] = useState<string | null>(null);
  const shown = digits.replace(/(\d{4})(?=\d)/, '$1 ');
  const link = useLink()!;
  const [busy, run] = useBusy();
  const allow = async () => {
    setSays(null);
    if (!await requestUnlock(link)) return;
    try {
      await act('vpc.web.approve', { number: shown }, { quiet: true });
      toast('Browser connected', 'info', pc.name);
      // To the list of the devices, also when the chat opened this page; not when he has left it meanwhile.
      if (currentPath()[0] === pc.name && currentPath()[3] === 'approve') back();
    } catch (error) {
      const { code, msg } = asVpcError(error);
      if (code === 'cancelled') return;
      setSays(code === 'not_found' ? 'No browser shows this number. If you typed it correctly, somebody is in between: close that page.' : msg);
    }
  };
  return (
    <Screen title="Connect a browser">
      <form className={css.approve} onSubmit={(event) => { event.preventDefault(); if (digits.length === DIGITS && !busy) void run(allow); }}>
        <label htmlFor="number">The number that the browser shows</label>
        <input id="number" data-large value={shown} inputMode="numeric" pattern="[0-9 ]*" autoComplete="off" autoFocus placeholder="0000 0000"
          onChange={(event) => { setDigits(event.target.value.replace(/\D/g, '').slice(0, DIGITS)); setSays(null); }} />
        {says && <p className={css.error} role="alert">{says}</p>}
        <Button submit kind="primary" wide busy={busy} disabled={digits.length !== DIGITS}>Allow</Button>
      </form>
    </Screen>
  );
}

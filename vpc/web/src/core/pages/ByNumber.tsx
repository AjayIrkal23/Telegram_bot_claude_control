import { useRef, useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { formatClock } from '../lib/format.ts';
import login from '../login/login.module.css';
import { asVpcError } from '../net/error.ts';
import { getConfig } from '../state/app.ts';
import { useNow } from '../state/hooks.ts';
import { browserAndOs } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import type { NumberAsk } from '../types/wire.ts';
import css from './connect.module.css';

/**
 * Connecting a browser when no code is at hand (contracts 5.3). Nothing is sent before the tap. `signedIn`: the first control
 * of a browser that signed in, which said at its sign-in whose computer this is (25.4).
 */
export function ByNumber({ link, ask, onBack, signedIn }: { link: Link; ask: NumberAsk | null; onBack?: () => void; signedIn?: boolean }) {
  const [own, setOwn] = useState(ask?.own ?? true);          // after "Not allowed" he asks again for the same kind
  const [says, setSays] = useState<string | null>(null);
  const [crowded, setCrowded] = useState(false);              // strangers have used up the asking: only his code gets through
  const code = useRef<HTMLInputElement>(null);
  const waiting = ask?.state === 'waiting';
  const now = useNow(waiting);
  const start = async () => {
    setSays(null);
    const digits = code.current?.value.replace(/\D/g, '');
    try {
      await link.askByNumber({ ...browserAndOs(), own, ...(digits ? { window: digits } : {}) });
    } catch (error) {
      const { code: why, msg } = asVpcError(error);
      if (why === 'busy') setCrowded(true);
      setSays(why === 'door_closed' ? 'Too many tries. Open the app on your phone and tap Paired devices → Connect a browser.'
        : why === 'busy' ? 'Too many ask just now. Open the app on your phone: Paired devices, Connect a browser, and type the code that it shows here.'
          : why === 'offline' || why === 'timeout' ? `${link.pc.name} does not answer. Is it on?` : msg);
    }
  };
  if (waiting) {
    return (
      <div className={css.form}>
        <p className={css.number} aria-label={`Number ${ask.number}`}>{ask.number}</p>
        <p className={css.how}>Open the bot <b>@{getConfig().bot}</b> on your phone, tap Check, and type this number.</p>
        <p className={css.left} role="status">{formatClock((ask.until - now) / 1000)} left</p>
        <Button wide onClick={() => link.cancelNumber()}>Cancel</Button>
      </div>
    );
  }
  const ended = ask?.state === 'refused' ? 'Not allowed.' : ask ? 'Nobody answered in time.' : null;
  return (
    <div className={css.form}>
      {(says || ended) && <p className={css.error} role="alert">{says ?? ended}</p>}
      {crowded && (
        <label className={login.field}>Code from your phone
          <input ref={code} inputMode="numeric" autoComplete="one-time-code" maxLength={9} />
        </label>
      )}
      {!signedIn && (
        <div className={css.kinds} role="radiogroup" aria-label="Whose computer is this?">
          <button type="button" role="radio" aria-checked={own} onClick={() => setOwn(true)}>
            <b>My computer</b><span>Stays connected</span>
          </button>
          <button type="button" role="radio" aria-checked={!own} onClick={() => setOwn(false)}>
            <b>Only for today</b><span>Forgotten when this page closes</span>
          </button>
        </div>
      )}
      <Button kind="primary" wide onClick={start}>Connect this browser</Button>
      <Button kind="plain" onClick={() => { link.cancelNumber(); onBack?.(); }}>I have a code</Button>
    </div>
  );
}

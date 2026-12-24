import { useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { formatClock } from '../lib/format.ts';
import { asVpcError } from '../net/error.ts';
import { getConfig } from '../state/app.ts';
import { useNow } from '../state/hooks.ts';
import { browserAndOs } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import type { NumberAsk } from '../types/wire.ts';
import css from './connect.module.css';

/** Connecting a browser when no code is at hand (contracts 5.3). Nothing is sent before the tap. */
export function ByNumber({ link, ask, onBack }: { link: Link; ask: NumberAsk | null; onBack?: () => void }) {
  const [own, setOwn] = useState(true);
  const [says, setSays] = useState<string | null>(null);
  const waiting = ask?.state === 'waiting';
  const now = useNow(waiting);
  const start = async () => {
    setSays(null);
    try {
      await link.askByNumber({ ...browserAndOs(), own });
    } catch (error) {
      const { code, msg } = asVpcError(error);
      setSays(code === 'door_closed' ? 'Too many tries. Open the app on your phone and tap Paired devices → Connect a browser.'
        : code === 'offline' || code === 'timeout' ? `${link.pc.name} does not answer. Is it on?` : msg);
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
      <div className={css.kinds} role="radiogroup" aria-label="Whose computer is this?">
        <button type="button" role="radio" aria-checked={own} onClick={() => setOwn(true)}>
          <b>My computer</b><span>Stays connected</span>
        </button>
        <button type="button" role="radio" aria-checked={!own} onClick={() => setOwn(false)}>
          <b>Only for today</b><span>Forgotten when this page closes</span>
        </button>
      </div>
      <Button kind="primary" wide onClick={start}>Connect this browser</Button>
      <Button kind="plain" onClick={() => { link.cancelNumber(); onBack?.(); }}>I have a code</Button>
    </div>
  );
}

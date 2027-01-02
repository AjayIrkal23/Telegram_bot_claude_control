import { useState } from 'react';
import { Button, requestUnlock, useLink, useLinkState, usePc, type VpcError } from '../../core/index.ts';
import overview from '../overview/overview.module.css';
import css from './system.module.css';

/** A reading that went wrong while older values are on view (contracts 10.4): why they are old stands above them, and `again` asks once more. */
export function Trouble({ error, again }: { error: VpcError | null; again?: () => unknown }) {
  const pc = usePc();
  const link = useLink();
  const { state } = useLinkState();
  // While it asks again there is no new answer yet: what went wrong stays, so that the button can show that it asks.
  const [held, setHeld] = useState<VpcError | null>(null);
  const shown = error ?? held;
  if (!shown) return null;
  const locked = shown.code === 'locked';
  // It may be open again already: then there is nothing to unlock, and only the reading is still missing.
  const unlock = () => { if (link?.get().unlocked) again?.(); else if (link) void requestUnlock(link); };
  const retry = () => {
    const answer = again?.();
    if (!(answer instanceof Promise)) return answer;
    setHeld(shown);
    return answer.finally(() => setHeld(null));
  };
  return (
    <div className={`${css.trouble} ${overview.beside}`} role="alert">
      <p>{locked ? `${pc.name} is locked.` : shown.msg || `${pc.name} could not read this.`}</p>
      {locked && <Button onClick={unlock}>Unlock {pc.name}</Button>}
      {again && !locked && state !== 'offline' && <Button onClick={retry}>Try again</Button>}
    </div>
  );
}

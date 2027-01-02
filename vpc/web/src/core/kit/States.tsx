import { useEffect, useState, type ReactNode } from 'react';
import { requestUnlock } from '../act/unlock.tsx';
import type { VpcError } from '../net/error.ts';
import { getConfig } from '../state/app.ts';
import { useLink, useLinkState, usePc } from '../state/hooks.ts';
import { openChat } from '../telegram/telegram.ts';
import type { IconType } from '../types/area.ts';
import { Button } from './Button.tsx';
import css from './states.module.css';

const SKELETON_MS = 150;
const SILENT_MS = 10_000;

export type EmptyProps = {
  /** What is missing, or what went wrong. */
  text: ReactNode;
  /** One short sentence more. */
  note?: ReactNode;
  action?: ReactNode; children?: ReactNode;
  /** Not drawn: the sentence says it. */
  icon?: IconType;
};

/** What is missing, and the one thing to do about it. */
export function Empty({ text, note, action, children }: EmptyProps) {
  return (
    <div className={css.state}>
      <b>{text}</b>
      {note && <p>{note}</p>}
      {children}
      {action && <div className={css.buttons}>{action}</div>}
    </div>
  );
}

/**
 * Nothing for 150 ms, then the shape of what comes; after 10 s it says that the PC has not answered, and at once when the PC is
 * gone, because then nothing would fill it. `shape`: rows of a list, tiles of an overview, or one block.
 */
export function Loading({ shape = 'rows', count = 4, onRetry }: { shape?: 'rows' | 'tiles' | 'block'; count?: number; onRetry?: () => void }) {
  const pc = usePc();
  const link = useLink();
  const [phase, setPhase] = useState<'still' | 'skeleton' | 'silent'>('still');
  const [round, setRound] = useState(0);      // after "Try again" the wait begins anew
  useEffect(() => {
    const first = window.setTimeout(() => setPhase('skeleton'), SKELETON_MS);
    const second = window.setTimeout(() => setPhase('silent'), SILENT_MS);
    return () => { clearTimeout(first); clearTimeout(second); };
  }, [round]);
  const gone = useLinkState().state === 'offline';
  if (phase === 'still' && !gone) return null;
  if (phase === 'silent' || gone) {
    return (
      <Empty text={`${pc.name} ${gone ? 'does not answer' : 'has not answered'}.`} action={(
        <>
          {/* The page's own handler stands on the button itself, as in `ErrorState`: the press tool tells the pages apart by it. */}
          <span className={css.through} onClick={() => { setPhase('skeleton'); setRound(round + 1); link?.retry(); }}>
            <Button kind="primary" onClick={onRetry}>Try again</Button>
          </span>
          <Button onClick={() => openChat(getConfig().bot)}>Use the chat</Button>
        </>
      )} />
    );
  }
  return (
    <div className={css.skeleton} data-shape={shape} role="status" aria-label={`Loading from ${pc.name}`}>
      {Array.from({ length: shape === 'block' ? 1 : count }, (_, i) => <span key={i}><i /><i /></span>)}
    </div>
  );
}

/** What went wrong in the PC's words, and the way on: unlock, or try again. */
export function ErrorState({ error, onRetry }: { error: VpcError; onRetry?: () => void }) {
  const pc = usePc();
  const link = useLink();
  if (error.code === 'locked' || error.code === 'need_pin_setup') {
    return (
      <Empty text={`${pc.name} is locked.`}
        action={<Button kind="primary" onClick={() => { if (link) void requestUnlock(link); }}>Unlock {pc.name}</Button>} />
    );
  }
  return (
    <Empty text={error.msg || `${pc.name} could not read this.`}
      action={onRetry && <Button onClick={onRetry}>Try again</Button>} />
  );
}

import { IconLock, IconPlugConnectedX, IconRefresh } from '@tabler/icons-react';
import { useEffect, useState, type ReactNode } from 'react';
import { requestUnlock } from '../act/unlock.tsx';
import type { VpcError } from '../net/error.ts';
import { getConfig } from '../state/app.ts';
import { useLink, usePc } from '../state/hooks.ts';
import { openChat } from '../telegram/telegram.ts';
import type { IconType } from '../types/area.ts';
import { Button } from './Button.tsx';
import css from './states.module.css';

const SKELETON_MS = 150;
const SILENT_MS = 10_000;

/** One sentence and the one thing to do about it. */
export function Empty({ text, action, icon: Icon, children }: { text: ReactNode; action?: ReactNode; icon?: IconType; children?: ReactNode }) {
  return (
    <div className={css.state}>
      {Icon && <Icon size={32} stroke={1.5} aria-hidden="true" />}
      <p>{text}</p>
      {children}
      {action && <div className={css.buttons}>{action}</div>}
    </div>
  );
}

/**
 * Nothing for 150 ms, then the shape of what comes; after 10 s it says that the PC has not answered. `shape`: rows of a list,
 * tiles of an overview, or one block.
 */
export function Loading({ shape = 'rows', count = 4, onRetry }: { shape?: 'rows' | 'tiles' | 'block'; count?: number; onRetry?: () => void }) {
  const pc = usePc();
  const link = useLink();
  const [phase, setPhase] = useState<'still' | 'skeleton' | 'silent'>('still');
  useEffect(() => {
    const first = window.setTimeout(() => setPhase('skeleton'), SKELETON_MS);
    const second = window.setTimeout(() => setPhase('silent'), SILENT_MS);
    return () => { clearTimeout(first); clearTimeout(second); };
  }, []);
  if (phase === 'still') return null;
  if (phase === 'silent') {
    return (
      <Empty icon={IconPlugConnectedX} text={`${pc.name} has not answered.`} action={(
        <>
          <Button kind="primary" icon={IconRefresh} onClick={() => { setPhase('skeleton'); link?.retry(); onRetry?.(); }}>Retry</Button>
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
      <Empty icon={IconLock} text={`${pc.name} is locked.`}
        action={<Button kind="primary" onClick={() => { if (link) void requestUnlock(link); }}>Unlock {pc.name}</Button>} />
    );
  }
  return (
    <Empty icon={IconPlugConnectedX} text={error.msg || `${pc.name} could not read this.`}
      action={onRetry && <Button icon={IconRefresh} onClick={onRetry}>Try again</Button>} />
  );
}

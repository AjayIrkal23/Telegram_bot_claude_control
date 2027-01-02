import { IconLock, IconPlugConnectedX } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Button, requestUnlock, useLink, usePc } from '../../../core/index.ts';
import { Unread } from '../../overview/Unread.tsx';
import type { LineState } from '../types/term.ts';
import css from './parts.module.css';

const QUIET_MS = 700;

/** What stands over the picture while no key arrives. What was seen last stays behind it, but not without the unlock. */
export function Notice({ line, first, onAgain, onGone }: { line: LineState; first: boolean; onAgain: () => void; onGone: () => void }) {
  const pc = usePc();
  const link = useLink();
  const [late, setLate] = useState(false);
  const waits = line.phase === 'connecting' || line.phase === 'away';
  useEffect(() => {                     // a short break is over before he has read a word of it
    if (!waits) { setLate(false); return undefined; }
    const timer = window.setTimeout(() => setLate(true), QUIET_MS);
    return () => clearTimeout(timer);
  }, [waits]);
  if (line.phase === 'open') return null;
  if (line.phase === 'locked') {
    return (
      <div className={css.cover}>
        <IconLock size={32} stroke={1.5} aria-hidden="true" />
        <p>{pc.name} is locked. What runs here goes on.</p>
        <Button kind="primary" onClick={() => { if (link) void requestUnlock(link); }}>Unlock {pc.name}</Button>
      </div>
    );
  }
  if (line.phase === 'gone') {
    return (
      <div className={css.cover}>
        <p>{line.status === 0 ? 'It has ended.' : 'It is closed.'}</p>
        <Button kind="primary" onClick={onGone}>Back</Button>
      </div>
    );
  }
  if (line.phase === 'ended') {
    return <p className={css.strip} role="status" data-ended>It has ended{line.status === null ? '' : ` with ${line.status}`}. You can still read it and copy from it.</p>;
  }
  if (first && line.why) return <div className={css.cover}><p role="alert">{line.why}</p><Button kind="primary" onClick={onAgain}>Try again</Button></div>;
  if (first) return <div className={css.cover}><Unread error={null} again={onAgain} count={1} /></div>;
  return late ? (
    <p className={css.strip} role="status">
      <IconPlugConnectedX size={18} stroke={1.8} aria-hidden="true" />
      <span>{line.why ?? `Reconnecting to ${pc.name}.`} What you type now is not sent.</span>
    </p>
  ) : null;
}

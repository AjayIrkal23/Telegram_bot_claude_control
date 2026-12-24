import { useEffect, useRef, useState } from 'react';
import { Button, inTelegram, openOutside, useAct, usePc, useSession, useTopic, url } from '../../../core/index.ts';
import type { Stage } from '../stage.ts';
import type { ViewerState } from '../types/view.ts';
import { overText } from '../words.ts';
import css from './notices.module.css';

const SILENT_MS = 10_000;

/** The same page outside Telegram, where a browser gives more of the keyboard. */
export const openInBrowser = (pc: string): void => openOutside(url(pc, `/?pc=${encodeURIComponent(pc)}&view=screen`));

/** Above the picture: why his input does not arrive, and the way to change that. */
export function Banner({ stage, view }: { stage: Stage | null; view: ViewerState }) {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  if (view.phase !== 'live') return null;
  if (view.control === 'face_guard') {
    return (
      <div className={css.banner} role="status">
        <p>Face Guard is locked. Your input is held.</p>
        {actions.has('guard.unlock') && <Button kind="primary" onClick={() => act('guard.unlock')}>Unlock Face Guard</Button>}
      </div>
    );
  }
  if (view.control) {
    const looks = view.control === 'view_only';
    return (
      <div className={css.banner} role="status">
        <p>{looks ? 'Looking only.' : `A person is using ${pc.name}. Input is held.`}</p>
        <Button kind="primary" onClick={() => stage?.viewer.send({ t: 'take_control' })}>{looks ? 'Take control' : 'Take over'}</Button>
      </div>
    );
  }
  return view.others ? <p className={css.others} role="status">Somebody is typing at {pc.name}.</p> : null;
}

/** Over the picture while there is none, or only an old one. */
export function Cover({ stage, view, onOther }: { stage: Stage | null; view: ViewerState; onOther?: () => void }) {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const silent = useSilent(view.phase === 'connecting');
  const over = view.phase === 'over' ? view.over : null;
  useOpened(over === 'locked', () => void stage?.viewer.start());
  if (view.phase === 'live') return null;
  const start = () => stage?.viewer.start(true);
  if (!over) {
    return (
      <div className={css.cover} role="status">
        <p>{silent ? `${pc.name} has not answered.` : 'Connecting…'}</p>
        {silent && <Button kind="primary" onClick={start}>Retry</Button>}
      </div>
    );
  }
  return (
    <div className={css.cover} role="alert">
      <p>{overText(over, pc.name, view.text)}</p>
      {over === 'locked' && actions.has('power.unlock') && (
        <Button kind="primary" onClick={async () => { await act('power.unlock'); await stage?.viewer.start(true); }}>Unlock</Button>
      )}
      {over === 'app_locked' && <Button kind="primary" onClick={start}>Unlock {pc.name}</Button>}
      {over === 'no_codec' && (inTelegram
        ? <Button kind="primary" onClick={() => openInBrowser(pc.name)}>Open in browser</Button>
        : <Button kind="primary" onClick={start}>Try again</Button>)}
      {over === 'monitor_gone' && (onOther
        ? <Button kind="primary" onClick={onOther}>Another monitor</Button>
        : <Button kind="primary" onClick={start}>Try again</Button>)}
      {['logout', 'stopped', 'refused'].includes(over) && <Button kind="primary" onClick={start}>Try again</Button>}
    </div>
  );
}

function useSilent(waits: boolean): boolean {
  const [silent, setSilent] = useState(false);
  useEffect(() => {
    if (!waits) return undefined;
    const timer = window.setTimeout(() => setSilent(true), SILENT_MS);
    return () => { clearTimeout(timer); setSilent(false); };
  }, [waits]);
  return silent;
}

/** Somebody has unlocked the desktop at the PC itself: the picture comes back without a tap. */
function useOpened(waits: boolean, opened: () => void): void {
  const { data } = useTopic<{ rows: { locked: boolean }[] }>('sessions', undefined, { pause: !waits });
  const locked = waits && data ? data.rows.some((row) => row.locked) : null;
  const before = useRef<boolean | null>(null);
  useEffect(() => {
    if (before.current && locked === false) opened();
    before.current = locked;
  }, [locked]);
}

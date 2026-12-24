import { useEffect, useRef, useState } from 'react';
import { SettingRows, useAct, useSession, useTopic, VpcError, type SettingRow } from '../../core/index.ts';
import css from './desktop.module.css';
import type { Displays } from './types.ts';

const CHECK_MS = 100;

/** Counts every time the settings of this panel may be others: changed at the PC, or he comes back to the app. */
export function useRevision(panel: string): number {
  const { data } = useTopic<Displays>('displays', { panel });
  const mark = data?.settings_rev ?? null;
  const [turn, setTurn] = useState(0);
  useEffect(() => { if (mark !== null) setTurn((n) => n + 1); }, [mark]);
  useEffect(() => {
    const back = () => { if (!document.hidden) setTurn((n) => n + 1); };
    document.addEventListener('visibilitychange', back);
    return () => document.removeEventListener('visibilitychange', back);
  }, []);
  return turn;
}

/** He types in these rows, or a sheet is open: what is new waits. */
const busy = (box: HTMLElement | null): boolean => Boolean(document.querySelector('dialog[open]'))
  || Boolean(box?.contains(document.activeElement) && /^(INPUT|TEXTAREA)$/.test(document.activeElement!.tagName));

/**
 * `SettingRows` that follow the PC. The new rows are read beside the old ones and take their place when they are there, so
 * that nothing blinks and no row shows a value that was not read.
 */
export function FreshRows({ panel, ids }: { panel: string; ids?: string[] }) {
  const turn = useRevision(panel);
  const [shown, setShown] = useState(turn);
  const live = useRef<HTMLDivElement>(null);
  const next = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (turn === shown) return undefined;
    const timer = window.setInterval(() => {
      if (next.current?.querySelector('[data-card]') && !busy(live.current)) setShown(turn);
    }, CHECK_MS);
    return () => clearInterval(timer);
  }, [turn, shown]);
  return (
    <>
      <div key={shown} ref={live} className={css.rows}><SettingRows panel={panel} ids={ids} /></div>
      {turn !== shown && <div key={turn} ref={next} className={css.rows} hidden><SettingRows panel={panel} ids={ids} /></div>}
    </>
  );
}

/** The rows of a panel for a page that draws some of them itself; read again with every revision. */
export function useRowList(panel: string): { rows: SettingRow[] | null; error: VpcError | null; reload: () => void } {
  const act = useAct();
  const { unlocked } = useSession();
  const turn = useRevision(panel);
  const [rows, setRows] = useState<SettingRow[] | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [again, setAgain] = useState(0);
  useEffect(() => {
    if (!unlocked) return undefined;
    let mine = true;
    act('settings.list', { panel }, { quiet: true }).then(
      (found: SettingRow[]) => { if (mine) { setRows(Array.isArray(found) ? found : []); setError(null); } },
      (reason: VpcError) => { if (mine) setError(reason); },
    );
    return () => { mine = false; };
  }, [act, panel, unlocked, turn, again]);
  return { rows, error, reload: () => setAgain((n) => n + 1) };
}

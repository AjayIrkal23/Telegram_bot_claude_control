import { useEffect, useRef, useState } from 'react';
import { SettingRows, useAct, useSession, useTopic, VpcError, type SettingRow } from '../../core/index.ts';
import css from './desktop.module.css';
import type { Displays } from './types.ts';

/** Core's `SettingRows`, which follow the PC by themselves, in the wrapper that this area's styles hang on. */
export function FreshRows({ panel, ids }: { panel: string; ids?: string[] }) {
  return <div className={css.rows}><SettingRows panel={panel} ids={ids} /></div>;
}

/** Counts every time the settings of this panel may be others: changed at the PC, or he comes back to the app. */
function useRevision(panel: string): number {
  const { data } = useTopic<Displays>('displays', { panel });
  const mark = data?.settings_rev ?? null;
  const known = useRef<string | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (mark === null) return;
    if (known.current !== null && known.current !== mark) setTurn((n) => n + 1);   // the first one is what was just read
    known.current = mark;
  }, [mark]);
  useEffect(() => {
    const back = () => { if (!document.hidden) setTurn((n) => n + 1); };
    document.addEventListener('visibilitychange', back);
    return () => document.removeEventListener('visibilitychange', back);
  }, []);
  return turn;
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

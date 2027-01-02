import { useCallback, useEffect, useState } from 'react';
import { SettingRows, useAct, useChanges, useSession, VpcError, type SettingRow } from '../../core/index.ts';
import { useNever } from '../overview/useNever.ts';
import css from './desktop.module.css';

/**
 * Core's `SettingRows`, which follow the PC by themselves, in the wrapper that this area's styles hang on. They draw bars for a PC that is
 * away before they were read, so they are left out then, and the page says it. `unread`: the page has read nothing of its own either.
 * While the PC does not answer, its fields and keys are grey: the core greys only the switches and choices.
 */
export function FreshRows({ panel, ids, unread }: { panel: string; ids?: string[]; unread?: boolean }) {
  const never = useNever();
  const { state } = useSession();
  if (never || (unread && state === 'offline')) return null;
  return (
    <fieldset className={css.rows} disabled={state === 'offline' || state === 'connecting'}><SettingRows panel={panel} ids={ids} /></fieldset>
  );
}

/** The rows of a panel for a page that draws some of them itself; read again when they may be others, or after the PC was away. */
export function useRowList(panel: string): { rows: SettingRow[] | null; error: VpcError | null; reload: () => void } {
  const act = useAct();
  const { unlocked, state } = useSession();
  const [rows, setRows] = useState<SettingRow[] | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [turn, setTurn] = useState(0);
  const reload = useCallback(() => setTurn((n) => n + 1), []);
  useChanges(panel, undefined, unlocked, reload);
  useEffect(() => {
    if (!unlocked || state === 'offline' || state === 'connecting') return undefined;
    let mine = true;
    act('settings.list', { panel }, { quiet: true }).then(
      (found: SettingRow[]) => { if (mine) { setRows(Array.isArray(found) ? found : []); setError(null); } },
      (reason: VpcError) => { if (mine) setError(reason); },
    );
    return () => { mine = false; };
  }, [act, panel, unlocked, state, turn]);
  return { rows, error, reload };
}

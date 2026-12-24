import { useCallback, useContext, useEffect, useState } from 'react';
import { asVpcError, type VpcError } from '../net/error.ts';
import { NeedUnlockContext, useLink, useLinkState } from '../state/hooks.ts';
import type { PcName } from '../types/pc.ts';
import type { SettingRow } from '../types/registry.ts';

export type Rows = {
  rows: SettingRow[] | null; error: VpcError | null; reload: () => void;
  /** Puts the value there that the PC has just confirmed. */
  put: (id: string, value: unknown) => void;
};

/** The rows of one panel (contracts 10.5), read again after an unlock, a new connection and the end of a change. */
export function useRows(panel: string | null, pc?: PcName): Rows {
  const link = useLink(pc);
  const { state, unlocked, changes } = useLinkState(pc);
  const needUnlock = useContext(NeedUnlockContext);
  const [rows, setRows] = useState<SettingRow[] | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [turn, setTurn] = useState(0);
  const waiting = changes.some(({ kind }) => kind === 'rev');
  useEffect(() => { setRows(null); setError(null); }, [panel, link]);
  useEffect(() => {
    if (!link || !panel || state === 'connecting' || state === 'offline' || state === 'unpaired') return undefined;
    if (!unlocked) { needUnlock?.(); }
    let mine = true;
    link.request('settings.list', { panel }).then(
      (found) => { if (mine) { setRows(found as SettingRow[]); setError(null); } },
      (reason) => { if (mine) setError(asVpcError(reason)); },
    );
    return () => { mine = false; };
  }, [link, panel, state, unlocked, waiting, turn]);
  const reload = useCallback(() => setTurn((n) => n + 1), []);
  const put = useCallback((id: string, value: unknown) =>
    setRows((old) => old && old.map((row) => (row.id === id ? { ...row, value } : row))), []);
  return { rows, error, reload, put };
}

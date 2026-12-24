import { useCallback, useContext, useEffect, useRef, useState } from 'react';
import { asVpcError, type VpcError } from '../net/error.ts';
import { NeedUnlockContext, useLink, useLinkState, useTopicState } from '../state/hooks.ts';
import { onVisible } from '../state/visible.ts';
import type { PcName } from '../types/pc.ts';
import type { SettingRow } from '../types/registry.ts';

export type Rows = {
  rows: SettingRow[] | null; error: VpcError | null; reload: () => void;
  /** Puts the value there that the PC has just confirmed. */
  put: (id: string, value: unknown) => void;
};

/** Shorter than the quiet that the PC waits for before it sends a mark (agent/desktop/topic.py), so that a stream of them cannot hold up the reading. */
const BURST_MS = 200;

/**
 * Asks for the rows again when they may be others: the PC says that a value of this panel changed (`settings_rev` of the topic `displays`), or he
 * comes back to the app. While nothing changes no request goes out: it would count as use and put off the lock.
 */
export function useChanges(panel: string | null, pc: PcName | undefined, unlocked: boolean, reload: () => void): void {
  const { data } = useTopicState('displays', panel ? { panel } : {}, { pc, pause: !panel || !unlocked });
  const mark = (data as { settings_rev?: string | null } | null)?.settings_rev ?? null;
  const known = useRef<string | null>(null);
  useEffect(() => { known.current = null; }, [panel, pc]);
  // Several marks close together are one request.
  const timer = useRef(0);
  useEffect(() => {
    if (mark === null) return;
    if (known.current !== null && known.current !== mark) {
      clearTimeout(timer.current);
      timer.current = window.setTimeout(reload, BURST_MS);
    }
    known.current = mark;
  }, [mark, panel, pc, reload]);
  useEffect(() => () => clearTimeout(timer.current), [panel, pc, reload]);
  useEffect(() => onVisible((visible) => { if (visible) reload(); }), [reload]);
}

/** The rows of one panel (contracts 10.5), read again after an unlock, a new connection, the end of a change and a change at the PC. The old ones stay until the new are there. */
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
  useChanges(panel, pc, unlocked, reload);
  const put = useCallback((id: string, value: unknown) =>
    setRows((old) => old && old.map((row) => (row.id === id ? { ...row, value } : row))), []);
  return { rows, error, reload, put };
}

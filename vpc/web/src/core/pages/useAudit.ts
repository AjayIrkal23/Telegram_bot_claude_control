import { useCallback, useContext, useEffect, useState } from 'react';
import { useAct } from '../act/useAct.ts';
import { asVpcError, VpcError } from '../net/error.ts';
import { NeedUnlockContext, useSession } from '../state/hooks.ts';
import type { AuditRow } from '../types/devices.ts';

const AGAIN_MS = 30_000;
const LOCKED = new VpcError('locked', 'Locked');

export type Audit = { rows: AuditRow[] | null; more: boolean; error: VpcError | null; read: (before?: number) => Promise<void> };

/**
 * The audit log of the PC, read once and on demand, with `follow` again and again. It needs the unlock: while the PC is locked nothing is asked and
 * nothing shown, and a page opens the unlock sheet as `useTopic` does.
 */
export function useAudit(limit: number, on = true, follow = on): Audit {
  const act = useAct();
  const { state, unlocked } = useSession();
  const needUnlock = useContext(NeedUnlockContext);
  const [rows, setRows] = useState<AuditRow[] | null>(null);
  const [more, setMore] = useState(false);
  const [error, setError] = useState<VpcError | null>(null);
  const read = useCallback(async (before?: number) => {
    try {
      const answer = await act('vpc.audit', { limit, ...(before === undefined ? {} : { before }) }, { quiet: true }) as { rows: AuditRow[]; more: boolean };
      setRows((old) => (before === undefined ? answer.rows : [...(old ?? []), ...answer.rows]));
      setMore(answer.more);
      setError(null);
    } catch (reason) {
      setError(asVpcError(reason));
    }
  }, [act, limit]);
  const there = on && (state === 'ready' || state === 'locked');
  const may = there && unlocked;
  const shut = there && !unlocked;
  useEffect(() => { if (may) void read(); }, [may, read]);
  useEffect(() => {
    if (!shut) return;
    setRows(null);
    needUnlock?.();
  }, [shut, needUnlock]);
  useEffect(() => {
    if (!may || !follow) return undefined;
    const timer = window.setInterval(() => void read(), AGAIN_MS);
    return () => clearInterval(timer);
  }, [may, follow, read]);
  return { rows: shut ? null : rows, more, error: shut ? LOCKED : error, read };
}

import { useEffect, useState } from 'react';
import { Button, useAct, usePc, useSession, type VpcError } from '../../../core/index.ts';
import type { Folders } from '../types/term.ts';
import css from './list.module.css';

const HOMES = new Map<string, string>();
/** His home folder on that PC, once any page has asked for the folders: for a page that shows one path and asks nothing for it. */
export const knownHome = (pc: string): string | undefined => HOMES.get(pc);

/** The folders that he used on this PC, and its projects. While they are not there `error` says why, or nothing: they are on the way. */
export function useFolders(when = true, again?: unknown): { folders: Folders | null; error: VpcError | null; retry: () => void } {
  const act = useAct();
  const { name } = usePc();
  const { unlocked } = useSession();
  const [folders, setFolders] = useState<Folders | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [round, setRound] = useState(0);
  useEffect(() => {
    if (!when) return undefined;
    let over = false;
    act('term.folders', {}, { quiet: true }).then(
      (found) => { if (!over) { HOMES.set(name, (found as Folders).home); setFolders(found as Folders); setError(null); } },
      (failed) => { if (!over) setError(failed as VpcError); },
    );
    return () => { over = true; };
  }, [act, when, again, round]);
  // Kept for after the unlock; behind the lock nobody gets the names of his folders.
  return { folders: unlocked ? folders : null, error: folders ? null : error, retry: () => { setError(null); setRound((n) => n + 1); } };
}

/** In the place of the folders, where it is one part of a page: what failed, in the PC's words, and the way on. */
export function FoldersFailed({ error, onRetry }: { error: VpcError; onRetry: () => void }) {
  const pc = usePc();
  return (
    <div className={css.unread} role="alert">
      <b>The folders of {pc.name} could not be read.</b>
      <p>{error.msg}</p>
      <Button onClick={onRetry}>Try again</Button>
    </div>
  );
}

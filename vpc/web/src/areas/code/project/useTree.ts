import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useAct, useSession, useSystem, type VpcError } from '../../../core/index.ts';
import type { Entry, Git } from '../types/code.ts';
import { useBell } from '../work/bell.ts';
import type { Desk } from '../work/desk.ts';
import { asError } from '../work/error.ts';
import { marksOf, rowsOf, type Folders, type Row } from './tree.ts';

const AGAIN_MS = 20_000;
/** So many files of one folder stand in the tree; the rest finds "Find file". */
const MOST = 5000;

/** The tree of a project, kept while the app lives: coming back he finds the folders open that he had open. */
type Kept = { folders: Map<string, Entry[] | null>; open: Set<string>; top: number };
const kept = new Map<string, Kept>();
export const forgetTrees = (): void => kept.clear();

export type Tree = { rows: Row[]; error: VpcError | null; toggle: (path: string, open?: boolean) => void; again: () => void; kept: Kept; reveal: (path: string) => void };

export function useTree(desk: Desk, root: string, git: Git | null): Tree {
  const act = useAct();
  const { path } = useSystem();
  const { unlocked, state } = useSession();
  const key = `${desk.pc} ${root}`;
  if (!kept.has(key)) kept.set(key, { folders: new Map(), open: new Set(), top: 0 });
  const own = kept.get(key)!;
  const [drawn, draw] = useState(0);
  const [error, setError] = useState<VpcError | null>(null);
  const reading = useRef(new Set<string>());

  const read = useCallback(async (folder: string) => {
    if (reading.current.has(folder)) return;
    reading.current.add(folder);
    try {
      const all: Entry[] = [];
      for (let page = 0; ; page += 1) {
        const { entries, total } = await act('files.list', { path: folder, hidden: true, sort: 'name', desc: false, page }, { quiet: true });
        all.push(...entries);
        if (!entries.length || all.length >= Math.min(total, MOST)) break;
      }
      own.folders.set(folder, all);
      if (folder === root) setError(null);
    } catch (failed) {
      const why = asError(failed);
      if (why.code === 'not_found' || why.code === 'refused') { own.folders.delete(folder); own.open.delete(folder); }
      if (folder === root) setError(why);
    } finally { reading.current.delete(folder); }
    draw((n) => n + 1);
  }, [act, own, root]);

  const again = useCallback(() => { [root, ...own.open].forEach((folder) => void read(folder)); }, [own, read, root]);
  useEffect(() => { if (unlocked && state === 'ready') again(); }, [again, unlocked, state]);
  // Claude makes and moves files all the time. In a repository git says that something is different; elsewhere the page looks by itself.
  const told = git?.root ? git.rows.map(({ path: at, work }) => `${work}${at}`).join('\n') : '';
  const stirred = useBell(desk.stir);
  const first = useRef(true);
  useEffect(() => { if (first.current) first.current = false; else again(); }, [told, stirred]);
  useEffect(() => {
    const back = () => { if (document.visibilityState === 'visible') again(); };
    const timer = window.setInterval(back, AGAIN_MS);
    document.addEventListener('visibilitychange', back);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', back); };
  }, [again]);

  const toggle = useCallback((folder: string, open = !own.open.has(folder)) => {
    if (open) { own.open.add(folder); if (!own.folders.has(folder)) own.folders.set(folder, null); void read(folder); } else own.open.delete(folder);
    draw((n) => n + 1);
  }, [own, read]);
  /** Opens every folder on the way to it. */
  const reveal = useCallback((file: string) => {
    for (const { path: folder } of path.parts(path.folder(file))) if (folder.startsWith(path.join(root, '')) && !own.open.has(folder)) toggle(folder, true);
  }, [own, path, root, toggle]);

  const relative = useCallback((at: string) => at.slice(path.join(root, '').length).replaceAll('\\', '/'), [path, root]);
  const marks = useMemo(() => marksOf(git, relative), [git, relative]);
  const rows = useMemo(() => rowsOf(root, own.folders as Folders, own.open, path.join, marks), [root, own, path, marks, drawn]);
  return { rows, error: own.folders.get(root) ? null : error, toggle, again, kept: own, reveal };
}

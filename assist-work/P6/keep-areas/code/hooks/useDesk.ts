import { useEffect, useMemo } from 'react';
import { toast, useAct, useLinkState, useTopic } from '../../../core/index.ts';
import { besideHis } from '../diff/twoVersions.ts';
import { committed } from '../editor/since.ts';
import { callsOf } from '../lib/calls.ts';
import { take } from '../lib/shape.ts';
import type { FileRow, Git } from '../types/code.ts';
import { useBell } from '../work/bell.ts';
import { deskOf, forgetDesk, type Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import { heard } from '../work/versions.ts';

/** The desk of this PC, joined with its connection: the calls, the open files that the PC watches, and what may stay on this device. */
export function useDesk(pc: string): Desk {
  const act = useAct();
  const state = useLinkState();
  const desk = deskOf(pc);
  useBell(desk.bell);
  desk.calls = useMemo(() => callsOf(act), [act]);
  desk.drafts.guest = Boolean(state.guest);
  desk.beside = (original) => besideHis(original, pc);
  desk.onFull = () => toast('Twelve files are open, all with changes. Save or close one first.', 'warn', pc);
  const paths = desk.files.filter(({ root, phase }) => !root && phase === 'open').map(({ path }) => path);
  const { data, stale } = useTopic<{ rows: FileRow[] }>('code_files', { paths }, { pause: state.unlocked && !paths.length });
  useEffect(() => { if (data && !stale) heard(desk, data.rows); }, [desk, data, stale]);
  // Taken off the list of this PC: the core deletes the drafts, and here nothing of its files stays either.
  useEffect(() => { if (state.state === 'unpaired') forgetDesk(pc); }, [pc, state.state]);
  return desk;
}

export function useGit(root: string | undefined, on: boolean): Git | null {
  const { data } = useTopic<Git>('git', { path: root ?? '' }, { pause: !on || !root });
  return on ? data : null;
}

/** Beyond this comparing with every pause of his typing is felt. */
const MOST = 400_000;

/** Tells the editor the text of the last commit, for the marks beside the lines. A file that git calls unchanged is that text itself. */
export function useCommitted(file: OpenFile | null, git: Git | null): void {
  const act = useAct();
  const open = file?.phase === 'open' && !file.root && git?.root && file.state.doc.length < MOST ? file : null;
  const at = open && git?.root ? open.path.slice(git.root.length + 1).replaceAll('\\', '/') : '';
  const row = git?.root ? git.rows.find(({ path }) => path === at) : undefined;
  const fresh = Boolean(git?.root && [...git.rows.filter(({ work }) => work === '?'), ...git.ignored.map((path) => ({ path }))].some(({ path }) => (path.endsWith('/') ? at.startsWith(path) : path === at)));
  const told = !open || !at || fresh ? 'none' : row ? `${row.index}${row.work}` : 'same';
  useEffect(() => {
    if (!open) return undefined;
    let mine = true;
    const tell = (old: string | null) => { if (mine) open.apply({ effects: committed.of(old === null ? null : take(old).doc) }); };
    if (told === 'none') tell(null);
    else if (told === 'same') { if (open.saved) open.apply({ effects: committed.of(open.saved) }); }
    else act('code.diff', { path: open.path, base: 'head' }, { quiet: true }).then(({ old }) => tell(old), () => tell(null));
    return () => { mine = false; };
  }, [act, open, told, open?.base]);
}

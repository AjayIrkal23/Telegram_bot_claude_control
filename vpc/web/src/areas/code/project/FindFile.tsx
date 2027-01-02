import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { Empty, ErrorState, Loading, SearchField, Sheet, useAct, useSystem, type VpcError } from '../../../core/index.ts';
import type { Place, Project } from '../types/code.ts';
import { placeIn } from '../editor/commands.ts';
import type { Desk } from '../work/desk.ts';
import { asError } from '../work/error.ts';
import { best } from './names.ts';
import { Lines } from './Lines.tsx';
import rows_ from './lines.module.css';
import css from './project.module.css';
import { FileName } from '../../../core/kit/FileName.tsx';

type Names = { names: string[]; more: boolean; at: number };
/** The last list of each project stands there at once. A large one has 3 MB, so on a phone it is not fetched at every opening; but always when what he wants is not in it. */
const kept = new Map<string, Names>();
export const forgetNames = (): void => kept.clear();
const FRESH_MS = 60_000;
const AGAIN_MS = 5000;

function useNames(desk: Desk, root: string): { found: Names | null; error: VpcError | null; again: (older?: number) => void } {
  const act = useAct();
  const key = `${desk.pc} ${root}`;
  const [found, setFound] = useState<Names | null>(kept.get(key) ?? null);
  const [error, setError] = useState<VpcError | null>(null);
  const asking = useRef(false);
  const again = useCallback((older = 0) => {
    if (asking.current || Date.now() - (kept.get(key)?.at ?? 0) < older) return;
    asking.current = true;
    act('code.names', { root }, { quiet: true }).then((names: Names) => { kept.set(key, { ...names, at: Date.now() }); setFound(kept.get(key)!); setError(null); }, (failed) => setError(asError(failed)))
      .finally(() => { asking.current = false; });
  }, [act, key, root]);
  useEffect(() => again(FRESH_MS), [again]);
  return { found, error, again };
}

/** "app.ts:42" opens at that line. Without a word it offers what is open. */
export function FindFile({ desk, project, onOpen, onClose }: { desk: Desk; project: Project; onOpen: (path: string, place?: Place) => void; onClose: () => void }) {
  const { path } = useSystem();
  const { found, error, again } = useNames(desk, project.root);
  const [text, setText] = useState('');
  const [at, setAt] = useState(0);
  const [, words, line] = /^(.*?)(:\d[\d:]*)?$/.exec(text) ?? ['', text, ''];
  const wanted = useDeferredValue(words);
  const start = path.join(project.root, '');
  const names = useMemo(() => (found && wanted.trim() ? best(found.names, wanted) : desk.files.filter(({ root, path: one }) => !root && one.startsWith(start)).map(({ path: one }) => one.slice(start.length))), [found, wanted, desk, start]);
  // Claude may have made it a moment ago.
  useEffect(() => { if (wanted.trim() && !names.length) again(AGAIN_MS); }, [wanted, names.length, again]);
  const now = Math.min(at, names.length - 1);
  const open = (name: string | undefined) => { if (name) { onClose(); onOpen(path.join(project.root, name), (line && placeIn(line)) || undefined); } };
  return (
    <Sheet open onClose={onClose} title="Find file" wide>
      <div className={css.finder} onKeyDown={(event) => {
        const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
        if (!step || !names.length || !(event.target instanceof HTMLInputElement)) return;
        event.preventDefault();
        setAt((Math.max(0, now) + step + names.length) % names.length);
      }}>
        <SearchField autoFocus value={text} placeholder="A part of the name" onChange={(next) => { setText(next); setAt(0); }} onSubmit={() => open(names[Math.max(0, now)])} />
        <div className={css.results}>
          {error && !found ? <ErrorState error={error} onRetry={() => again()} /> : !found ? <Loading count={6} /> : names.length ? (
            <Lines items={names} role="listbox" label="Files" chosen={now} keyOf={(name) => name} onOpen={open}
              render={(name) => <div className={rows_.file}><span className={rows_.name} data-cut><b><FileName name={path.name(name)} /></b> <small>{path.folder(name)}</small></span></div>} />
          ) : wanted.trim() ? <Empty text={<span className={css.long}>{`No file of ${project.name} has "${wanted.trim()}" in its name.`}</span>} /> : null}
        </div>
        {found?.more && <p className={css.says}>{`${project.name} has more than ${found.names.length.toLocaleString('en-GB')} files. The others are not in this list.`}</p>}
      </div>
    </Sheet>
  );
}

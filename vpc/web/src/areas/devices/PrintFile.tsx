import { IconFile, IconFolder, IconLink } from '@tabler/icons-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, ErrorState, Loading, Row, Sheet, toast, useAct, usePc, useSession, useSystem, VpcError } from '../../core/index.ts';
import { Told } from './common.tsx';
import css from './dev.module.css';
import { pathArg, within } from './files.ts';
import type { FileEntry, FilePlace, Listing, Ref } from './types.ts';

type Folder = Listing & { page: number };

const SIGNS = { dir: [IconFolder, 'Folder'], file: [IconFile, 'File'], link: [IconLink, 'Link'], other: [IconFile, ''] } as const;
const nameOf = (entry: FileEntry): string => entry.kept?.title ?? entry.name;

/** Picks a file of the PC and prints it there. It starts in the home folder; a folder that cannot be opened leaves the last one on view. */
export function PrintFile({ printer, onClose }: { printer: string; onClose: () => void }) {
  const act = useAct();
  const pc = usePc();
  const paths = useSystem().path;
  const { unlocked } = useSession();
  const [seen, setSeen] = useState<Folder | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [printing, setPrinting] = useState(false);
  const turn = useRef(0);
  const here = useRef<Ref | null>(null);
  const folder = unlocked ? seen : null;          // what lies on the PC is not shown while it is locked

  const read = useCallback((at: Ref, page: number) => act('files.list', { ...pathArg(at), hidden: false, sort: 'name', desc: false, page }, { quiet: true }) as Promise<Listing>, [act]);
  /** The PC says only that it may not (`common/files/paths.py`): which folder, the sheet knows. */
  const named = useCallback((failed: unknown, at: Ref): VpcError => {
    const error = failed as VpcError;
    return error.extra.reason === 'permission' ? new VpcError(error.code, `You may not open ${paths.name(at.path)}.`, error.extra) : error;
  }, [paths]);
  /** The newest wish wins: an answer that was overtaken is dropped. */
  const show = useCallback(async (at: Ref, page = 0) => {
    const mine = ++turn.current;
    try {
      const found = await read(at, page);
      if (mine !== turn.current) return;
      here.current = at;
      setError(null);
      setSeen((old) => ({ ...found, page, entries: page && old ? [...old.entries, ...found.entries] : found.entries }));
    } catch (failed) {
      if (mine === turn.current) setError(named(failed, at));
    }
  }, [read, named]);
  const start = useCallback(async () => {
    setError(null);
    try {
      if (!here.current) {
        const { rows } = (await act('files.places', {}, { quiet: true })) as { rows: FilePlace[] };
        here.current = { path: rows.find((p) => p.id === 'home')?.path ?? rows.find((p) => p.id === 'root')?.path ?? '/' };
      }
      await show(here.current);
    } catch (failed) {
      setError(failed as VpcError);
    }
  }, [act, show]);
  useEffect(() => { void start(); }, [start, unlocked]);

  const at: Ref | null = folder ? { path: folder.path, b: folder.path_b } : null;
  const print = async (ref: Ref, name: string) => {
    setPrinting(true);
    try {
      // Quiet, because what follows says more than the "Done." that would stand above it.
      await act('print.file', { printer, ...pathArg(ref) }, { quiet: true });
      toast(`${name} is with ${printer}.`, 'info', pc.name);
      onClose();
    } catch (failed) {
      const { code, msg } = failed as VpcError;
      if (code !== 'locked') toast(msg || `${pc.name} could not print it.`, 'warn', pc.name);          // locked: the sheet itself offers the unlock
    } finally {
      setPrinting(false);
    }
  };
  /** A link says where it leads, not to what. Only when the PC says that it is no folder it goes to the printer. */
  const follow = async (ref: Ref, name: string) => {
    try {
      await read(ref, 0);
    } catch (failed) {
      return (failed as VpcError).code === 'not_found' ? print(ref, name) : setError(named(failed, ref));
    }
    return show(ref);
  };
  const open = (entry: FileEntry) => {
    const ref = within(at!, entry, paths);
    return entry.type === 'dir' ? show(ref) : entry.type === 'link' ? follow(ref, nameOf(entry)) : print(ref, nameOf(entry));
  };
  const rows = folder?.entries.filter((entry) => entry.type !== 'other') ?? [];
  const more = folder !== null && folder.total > folder.entries.length;
  return (
    <Sheet open onClose={onClose} title={`Print on ${printer}`} pc={pc.name} wide>
      <Told held={printing}>
        {/* With a folder on view a refusal is one line above it. */}
        {error && (folder ? <p className={css.warn}>{error.msg}</p> : <ErrorState error={error} onRetry={start} />)}
        {!folder && !error && <Loading />}
        {folder && (
          <>
            <p className={css.note}>{folder.path}</p>
            {folder.parent !== null && (
              <div className={css.buttons}><Button onClick={() => show({ path: folder.parent!, b: folder.parent_b })}>Up one folder</Button></div>
            )}
            {rows.map((entry) => {
              const [Sign, word] = SIGNS[entry.type];
              return <Row key={entry.b ?? entry.name} title={nameOf(entry)} lead={<Sign size={20} stroke={1.6} role="img" aria-label={word} />} onClick={() => open(entry)} />;
            })}
            {!rows.length && !more && <p className={css.pad}>{folder.total ? 'Nothing here can be printed.' : 'This folder is empty.'}</p>}
            {more && <div className={css.buttons}><Button onClick={() => show(at!, folder.page + 1)}>Show more</Button></div>}
          </>
        )}
      </Told>
    </Sheet>
  );
}

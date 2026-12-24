import { IconFile, IconFolder } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Button, ErrorState, Loading, Row, Sheet, useAct, usePc, useSession, VpcError } from '../../core/index.ts';
import css from './dev.module.css';

type Entry = { name: string; b?: string; type: 'dir' | 'file' | 'link' | 'other' };
type Listing = { path: string; parent: string | null; entries: Entry[]; total: number };

/** Picks a file of the PC and prints it there. It starts in the home folder. */
export function PrintFile({ printer, onClose }: { printer: string; onClose: () => void }) {
  const act = useAct();
  const pc = usePc();
  const { unlocked } = useSession();
  const [path, setPath] = useState<string | null>(null);
  const [page, setPage] = useState<{ data?: Listing; error?: VpcError }>({});
  useEffect(() => {
    let mine = true;
    const open = async () => {
      const at = path ?? ((await act('files.places', {}, { quiet: true })) as { rows?: { id: string; path?: string }[] }).rows?.find((p) => p.id === 'home')?.path ?? '/';
      const data: Listing = await act('files.list', { path: at, hidden: false, sort: 'name', desc: false, page: 0 }, { quiet: true });
      if (mine) setPage({ data });
    };
    open().catch((error: VpcError) => { if (mine) setPage({ error }); });
    return () => { mine = false; };
  }, [act, path, unlocked]);
  const { data, error } = page;
  const join = (name: string) => `${data!.path.replace(/\/$/, '')}/${name}`;
  const print = async (name: string) => {
    await act('print.file', { printer, path: join(name) });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={`Print on ${printer}`} pc={pc.name} wide>
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && (
        <>
          <p className={css.note}>{data.path}</p>
          {data.parent !== null && <Button onClick={() => setPath(data.parent)}>Up one folder</Button>}
          {data.entries.filter((e) => e.type !== 'other').map((e) => (
            <Row key={e.b ?? e.name} icon={e.type === 'dir' ? IconFolder : IconFile} title={e.name}
              absent={e.b ? 'This name cannot be sent to the printer.' : null}
              onClick={() => (e.type === 'dir' ? setPath(join(e.name)) : print(e.name))} />
          ))}
          {!data.entries.length && <p className={css.pad}>This folder is empty.</p>}
          {data.total > data.entries.length && <p className={css.note}>{data.total - data.entries.length} more are not shown.</p>}
        </>
      )}
    </Sheet>
  );
}

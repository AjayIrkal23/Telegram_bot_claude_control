import { IconArrowBackUp, IconCheck, IconFile, IconFolder, IconTrash, IconTrashX } from '@tabler/icons-react';
import { useCallback, useEffect, useState } from 'react';
import { Button, Empty, ErrorState, formatWhen, Loading, useAct, usePc, useSession, useSystem, VirtualList, type VpcError } from '../../../core/index.ts';
import browse from '../browse/browse.module.css';
import css from '../browse/entry.module.css';
import { MOST } from '../hooks/useFiles.ts';
import { shortPath } from '../lib/words.ts';
import type { Trashed } from '../types/files.ts';

/** What was thrown away, with its old folder. The same trash as at the desk of the PC. */
export function Trash({ home }: { home?: string }) {
  const pc = usePc();
  const act = useAct();
  const words = useSystem();
  const { actions, unlocked } = useSession();
  const [rows, setRows] = useState<Trashed[] | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  const load = useCallback(() => act('files.trash_list', {}, { quiet: true }).then(({ rows: found }) => { setRows(found); setError(null); setChosen(new Set()); }, setError), [act]);
  useEffect(() => { if (unlocked) void load(); else setRows(null); }, [load, unlocked]);
  const flip = (uri: string) => setChosen((old) => { const next = new Set(old); if (!next.delete(uri)) next.add(uri); return next; });
  const restore = async (uris: string[]) => { try { await act('files.restore', { uris }); } finally { await load(); } };
  const empty = async () => { await act('files.trash_empty'); await load(); };
  const when = (row: Trashed) => { const at = Date.parse(row.deleted); return Number.isNaN(at) ? '' : formatWhen(at / 1000); };
  return (
    <>
      <div className={browse.body} data-plain={!rows?.length || undefined}>
        {rows ? rows.length > 0 ? (
          <VirtualList items={rows} rowHeight={60} label="Trash" keyOf={({ uri }) => uri} render={(row) => {
            const on = chosen.has(row.uri);
            const Icon = on ? IconCheck : row.type === 'dir' ? IconFolder : IconFile;
            return (
              <div className={css.entry} data-chosen={on || undefined}>
                <button type="button" role="checkbox" aria-checked={on} aria-label={`Select ${row.name}`} className={css.mark} data-type={row.type} onClick={() => flip(row.uri)}>
                  <Icon size={22} stroke={1.7} aria-hidden="true" />
                </button>
                <div className={css.open}>
                  <span className={css.name} data-cut title={row.name}>{row.name}</span>
                  <span className={css.note} data-cut title={row.path}>{[shortPath(words.path.folder(row.path), home, words), when(row)].filter(Boolean).join(' · ')}</span>
                </div>
                {actions.has('files.restore') && <Button kind="plain" icon={IconArrowBackUp} label={`Restore ${row.name}`} onClick={() => restore([row.uri])} />}
              </div>
            );
          }} />
        ) : <Empty icon={IconTrash} text={`The trash of ${pc.name} is empty.`} /> : error ? <ErrorState error={error} onRetry={() => void load()} /> : <Loading count={6} onRetry={() => void load()} />}
      </div>
      {rows && rows.length > 0 && (
        <div className={browse.bar}>
          {chosen.size > 0 && <Button kind="primary" icon={IconArrowBackUp} disabled={chosen.size > MOST} onClick={() => restore([...chosen])}>{`Restore ${chosen.size}`}</Button>}
          {!chosen.size && actions.has('files.trash_empty') && <Button kind="danger" icon={IconTrashX} onClick={empty}>Empty the trash</Button>}
        </div>
      )}
    </>
  );
}

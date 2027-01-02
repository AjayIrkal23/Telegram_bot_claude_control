import { IconArrowBackUp, IconCheck, IconFile, IconFolder, IconTrash, IconTrashX } from '@tabler/icons-react';
import { useCallback, useEffect, useState } from 'react';
import { Button, Empty, ErrorState, formatWhen, useAct, usePc, useSession, useSystem, VirtualList, VpcError } from '../../../core/index.ts';
import { FileName } from '../../../core/kit/FileName.tsx';
import { Unread } from '../../overview/Unread.tsx';
import browse from '../browse/browse.module.css';
import css from '../browse/entry.module.css';
import { PathTail } from '../browse/PathTail.tsx';
import { Trouble } from '../browse/Trouble.tsx';
import { MOST } from '../hooks/useFiles.ts';
import { useAway, useShut } from '../hooks/useShut.ts';
import { shortPath } from '../lib/words.ts';
import type { Trashed } from '../types/files.ts';

/** What was thrown away, with its old folder. The same trash as at the desk of the PC. */
export function Trash({ home }: { home?: string }) {
  const pc = usePc();
  const act = useAct();
  const words = useSystem();
  const { actions, unlocked } = useSession();
  const shut = useShut();
  const away = useAway();
  const [rows, setRows] = useState<Trashed[] | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  const [total, setTotal] = useState(0);                 // more than the rows where one answer cannot hold them all
  const load = useCallback(() => act('files.trash_list', {}, { quiet: true }).then(({ rows: found, total: all = found.length }) => {
    setRows(found);
    setTotal(all);
    setError(null);
    setChosen(new Set());
  }, setError), [act]);
  useEffect(() => { if (unlocked) void load(); else setRows(null); }, [load, unlocked]);
  const flip = (uri: string) => setChosen((old) => { const next = new Set(old); if (!next.delete(uri)) next.add(uri); return next; });
  const restore = async (uris: string[]) => { try { await act('files.restore', { uris }); } finally { await load(); } };
  const empty = async () => { try { await act('files.trash_empty'); } finally { await load(); } };
  const when = (row: Trashed) => { const at = Date.parse(row.deleted); return Number.isNaN(at) ? '' : formatWhen(at / 1000); };
  const bin = words.system === 'windows' ? 'Recycle Bin' : 'trash';
  return (
    <>
      <div className={browse.body} data-plain={!rows?.length || undefined} data-away={(away && Boolean(rows)) || undefined}>
        {shut ? <ErrorState error={new VpcError('locked', '')} /> : rows ? rows.length > 0 ? (
          <VirtualList items={rows} rowHeight={60} label="Trash" keyOf={({ uri }) => uri} render={(row, i) => {
            const on = chosen.has(row.uri);
            const Icon = on ? IconCheck : row.type === 'dir' ? IconFolder : IconFile;
            return (
              <div className={css.entry} data-chosen={on || undefined} data-first={!chosen.has(rows[i - 1]?.uri) || undefined} data-last={!chosen.has(rows[i + 1]?.uri) || undefined}>
                <button type="button" role="checkbox" aria-checked={on} aria-label={`Select ${row.name}`} className={css.mark} data-type={row.type} onClick={() => flip(row.uri)}>
                  <Icon size={22} stroke={1.7} aria-hidden="true" />
                </button>
                {/* There is nothing to open here, so a tap on the name selects too, and Enter and Space on it do. */}
                <button type="button" className={css.open} onClick={() => flip(row.uri)}>
                  <span className={css.name} data-cut title={row.name}><FileName name={row.name} /></span>
                  {/* The date is always there; the folder it came from gives way. */}
                  <span className={`${css.note} ${css.lies}`} title={row.path}><PathTail path={shortPath(words.path.folder(row.path), home, words)} /><span>{when(row) && `· ${when(row)}`}</span></span>
                </button>
                {!away && actions.has('files.restore') && <Button kind="plain" icon={IconArrowBackUp} label={`Restore ${row.name}`} onClick={() => restore([row.uri])} />}
              </div>
            );
          }} />
        ) : <Empty icon={IconTrash} text={`The ${bin} of ${pc.name} is empty.`} /> : <Unread error={error} again={() => void load()} count={6} />}
      </div>
      {rows && <Trouble away={away} error={error} onRetry={load} />}
      {rows && total > rows.length && (
        <div className={browse.strip}><p>{`The last ${rows.length.toLocaleString('en-GB')} of ${total.toLocaleString('en-GB')}. The others are listed at the PC.`}</p></div>
      )}
      {!away && rows && rows.length > 0 && (
        <div className={browse.bar} data-foot>
          {chosen.size > 0 && <Button kind="primary" icon={IconArrowBackUp} disabled={chosen.size > MOST} onClick={() => restore([...chosen])}>{`Restore ${chosen.size}`}</Button>}
          {!chosen.size && actions.has('files.trash_empty') && <Button kind="danger" icon={IconTrashX} onClick={empty}>{`Empty the ${bin}`}</Button>}
        </div>
      )}
    </>
  );
}

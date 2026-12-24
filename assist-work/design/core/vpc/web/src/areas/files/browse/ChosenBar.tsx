import { IconCopy, IconDots, IconDownload, IconFolderSymlink, IconTrash, IconTrashX, IconX } from '@tabler/icons-react';
import { Button, useAct, usePc, useSession } from '../../../core/index.ts';
import { fetchFiles } from '../download.ts';
import { countOf, many } from '../lib/refs.ts';
import type { Ask, Item } from '../types/files.ts';
import css from './browse.module.css';

/** What can be done with everything that he has marked. */
export function ChosenBar({ items, root, onAsk, onAll, onNone, onDone, onFail }: {
  items: Item[]; root: boolean; onAsk: (ask: Ask) => void; onAll: () => unknown; onNone: () => void; onDone: () => void; onFail: (error: unknown) => void;
}) {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const has = (verb: string) => actions.has(`${root ? 'rfiles' : 'files'}.${verb}`);
  const refs = items.map(({ ref }) => ref);
  const trash = async () => {
    try { await act('files.trash', many(refs), { vars: { n: countOf(items) } }); onDone(); } catch (failed) { onFail(failed); throw failed; }
  };
  return (
    <div className={css.bar} data-icons role="toolbar" aria-label="Marked files">
      <Button kind="plain" icon={IconX} label="Mark nothing" onClick={onNone} />
      <output aria-label={`${items.length} marked`}>{items.length}</output>
      {has('download') && <Button kind="plain" icon={IconDownload} label="Download" onClick={() => fetchFiles(refs, { pc: pc.name, root, act })} />}
      {has('copy') && <Button kind="plain" icon={IconCopy} label="Copy to…" onClick={() => onAsk({ kind: 'copy', items })} />}
      {has('move') && <Button kind="plain" icon={IconFolderSymlink} label="Move to…" onClick={() => onAsk({ kind: 'move', items })} />}
      {has('trash') && <Button kind="plain" icon={IconTrash} label="Move to the trash" onClick={trash} />}
      {root && has('delete') && <Button kind="plain" icon={IconTrashX} label="Delete for good" onClick={() => onAsk({ kind: 'delete', items })} />}
      <Button kind="plain" icon={IconDots} label="More" onClick={() => onAsk({ kind: 'item', items })} />
      <Button kind="plain" onClick={onAll}>All</Button>
    </div>
  );
}

import { IconCopy, IconDeviceDesktopShare, IconDots, IconDownload, IconFolderSymlink, IconMessageShare, IconShare2, IconTrash, IconTrashX, IconX } from '@tabler/icons-react';
import { Button, useAct, useSession, useSize } from '../../../core/index.ts';
import { countOf, many } from '../lib/refs.ts';
import { useOut } from '../transfers/hooks/useOut.ts';
import type { Ask, Item } from '../types/files.ts';
import css from './browse.module.css';

/** What can be done with everything that he has marked: first the ways out of this PC, then what stays on it. On a phone in two rows, so that each has its place. */
export function ChosenBar({ items, root, onAsk, onAll, onNone, onDone, onFail }: {
  items: Item[]; root: boolean; onAsk: (ask: Ask) => void; onAll: () => unknown; onNone: () => void; onDone: () => void; onFail: (error: unknown) => void;
}) {
  const act = useAct();
  const wide = useSize() !== 'phone';
  const { actions } = useSession();
  const has = (verb: string) => actions.has(`${root ? 'rfiles' : 'files'}.${verb}`);
  const out = useOut(items, root, onAsk);
  const trash = async () => {
    try { await act('files.trash', many(items.map(({ ref }) => ref)), { vars: { n: countOf(items) } }); onDone(); } catch (failed) { onFail(failed); throw failed; }
  };
  return (
    <div className={css.bar} data-icons role="toolbar" aria-label="Marked files">
      <div className={css.marks}>
        <Button kind="plain" icon={IconX} label="Mark nothing" onClick={onNone} />
        <output aria-label={`${items.length} marked`}>{items.length}</output>
        <Button kind="plain" onClick={onAll}>All</Button>
      </div>
      <div className={css.does}>
        {out.download && <Button kind="plain" icon={IconDownload} label="Download" onClick={out.download} />}
        {out.share && <Button kind="plain" icon={IconShare2} label="Share…" onClick={out.share} />}
        {out.chat && <Button kind="plain" icon={IconMessageShare} label="Send to chat" onClick={out.chat} />}
        {out.over.map(({ pc, go }) => (wide ? <Button key={pc} onClick={go}>{`Copy to ${pc}`}</Button> : <Button key={pc} kind="plain" icon={IconDeviceDesktopShare} label={`Copy to ${pc}`} onClick={go} />))}
        {has('copy') && <Button kind="plain" icon={IconCopy} label="Copy to…" onClick={() => onAsk({ kind: 'copy', items })} />}
        {has('move') && <Button kind="plain" icon={IconFolderSymlink} label="Move to…" onClick={() => onAsk({ kind: 'move', items })} />}
        {has('trash') && <Button kind="plain" icon={IconTrash} label="Move to the trash" onClick={trash} />}
        {root && has('delete') && <Button kind="plain" icon={IconTrashX} label="Delete for good" onClick={() => onAsk({ kind: 'delete', items })} />}
        <Button kind="plain" icon={IconDots} label="More" onClick={() => onAsk({ kind: 'item', items })} />
      </div>
    </div>
  );
}

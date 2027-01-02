import { DownloadSheet, OverSheet } from '../transfers/OutSheets.tsx';
import { SendSheet } from '../transfers/SendSheet.tsx';
import { ShareOut } from '../transfers/ShareOut.tsx';
import type { Picked } from '../transfers/types.ts';
import type { Ask, Item, Look, Ref } from '../types/files.ts';
import { DeleteSheet } from './DeleteSheet.tsx';
import { DestSheet } from './DestSheet.tsx';
import { FolderSheet, SortSheet } from './FolderSheet.tsx';
import { ItemSheet } from './ItemSheet.tsx';
import { ModeSheet } from './ModeSheet.tsx';
import { NameSheet } from './NameSheet.tsx';
import { OwnerSheet } from './OwnerSheet.tsx';
import { PrintSheet } from './PrintSheet.tsx';
import { RootSheet } from './RootSheet.tsx';
import { StatSheet } from './StatSheet.tsx';

export type DialogsProps = {
  ask: Ask; at: Ref; root: boolean; look: Look; onLook: (patch: Partial<Look>) => void;
  onAsk: (ask: Ask) => void; onClose: () => void;
  /** Something was changed; `job` when the PC still works on it. */
  onDone: (made?: { job?: string }) => void;
  onFail: (error: unknown, items: Item[]) => void;
  /** Null where there is nothing to select. */
  onAll: (() => unknown) | null;
  onSizes: () => void; onEnter: (ref: Ref) => void;
  /** Files of this device that should go into the folder. */
  onPicked: (picked: Picked) => void;
};
export type ItemsProps = Pick<DialogsProps, 'root' | 'onClose' | 'onDone' | 'onFail'> & { items: Item[] };

/** One thing at a time lies over the page. */
export function Dialogs({ ask, at, root, look, onLook, onAsk, onClose, onDone, onFail, onSizes, onAll, onEnter, onPicked }: DialogsProps) {
  const done = (made?: { job?: string }) => { onClose(); onDone(made); };
  if (ask.kind === 'root') return <RootSheet to={ask.ref} why={ask.why} onClose={onClose} />;
  if (ask.kind === 'sort') return <SortSheet look={look} onLook={onLook} onClose={onClose} />;
  if (ask.kind === 'mkdir') return <NameSheet at={at} root={root} onClose={onClose} onDone={done} />;
  if (ask.kind === 'send') return <SendSheet dir={at} root={root} onPicked={onPicked} onFolder={() => onAsk({ kind: 'mkdir' })} onClose={onClose} />;
  if (!('items' in ask)) return <FolderSheet at={at} root={root} look={look} onLook={onLook} onAsk={onAsk} onSizes={onSizes} onAll={onAll} onEnter={onEnter} onClose={onClose} />;
  const { items } = ask;
  const common = { items, root, onClose, onDone: done, onFail };
  switch (ask.kind) {
    case 'item': return <ItemSheet {...common} onAsk={onAsk} onEnter={onEnter} />;
    case 'rename': return <NameSheet at={at} root={root} item={items[0]} onClose={onClose} onDone={done} />;
    case 'copy': case 'move': return <DestSheet {...common} kind={ask.kind} from={at} />;
    case 'delete': return <DeleteSheet {...common} />;
    case 'mode': return <ModeSheet {...common} />;
    case 'owner': return <OwnerSheet {...common} />;
    case 'stat': return <StatSheet item={items[0]} root={root} onClose={onClose} />;
    case 'print': return <PrintSheet item={items[0]} onClose={onClose} />;
    case 'download': return <DownloadSheet items={items} root={root} onClose={onClose} />;
    case 'share': return <ShareOut items={items} root={root} onClose={onClose} />;
    case 'over': return <OverSheet items={items} to={ask.to} onClose={onClose} />;
  }
}

import { IconCheck, IconFile, IconFolder, IconLink } from '@tabler/icons-react';
import { memo, useEffect } from 'react';
import { formatWhen } from '../../../core/index.ts';
import { useLongPress } from '../hooks/useLongPress.ts';
import { keyOf } from '../lib/refs.ts';
import { sizeOf, whenOf } from '../lib/words.ts';
import type { Item } from '../types/files.ts';
import css from './list.module.css';

const PASSING = 100;                    // ms that a page has to be on view before it is asked for: he may only be on his way through
/** They only tell a folder from a file; what kind of file it is says its name. */
const ICONS = { dir: IconFolder, link: IconLink, file: IconFile, other: IconFile };

export type EntryRowProps = {
  item: Item; index: number; wide: boolean; chosen: boolean; choosing: boolean; need: (index: number) => void;
  /** Whether the row above and the one below are chosen too: then they are one patch. */
  above?: boolean; below?: boolean;
  /** Files would go into this folder if he let go of them now. */
  aimed?: boolean;
  onOpen: (item: Item) => void; onChoose: (item: Item) => void; onMenu: (item: Item) => void;
};

/** One file or folder in one line. A tap opens it, or chooses it while others are chosen; the icon and a long press always choose. While he scrolls, a row that stays is not drawn again. */
export const EntryRow = memo(function EntryRow({ item, index, wide, chosen, choosing, need, above, below, aimed, onOpen, onChoose, onMenu }: EntryRowProps) {
  const Icon = chosen ? IconCheck : ICONS[item.type];
  const press = useLongPress({ onTap: () => (choosing ? onChoose(item) : onOpen(item)), onLong: () => onChoose(item), onMenu: () => onMenu(item) });
  useEffect(() => need(index), [need, index]);
  return (
    <div className={css.row} data-wide={wide || undefined} data-chosen={chosen || undefined} data-first={!above || undefined} data-last={!below || undefined}
      data-hidden={item.name.startsWith('.') || undefined} data-dir={item.type === 'dir' ? keyOf(item.ref) : undefined} data-aimed={aimed || undefined}>
      <button type="button" role="checkbox" aria-checked={chosen} aria-label={`Select ${item.name}`} className={css.mark} onClick={() => onChoose(item)}>
        <Icon size={20} stroke={1.6} aria-hidden="true" />
      </button>
      <button type="button" className={css.open} aria-label={item.type === 'dir' ? `${item.name}, folder` : item.name} {...press}>
        <span className={css.name} data-cut title={item.target ? `${item.name}, leads to ${item.target}` : item.name}>{item.name}</span>
        <span className={css.size}>{sizeOf(item)}</span>
        <span className={css.when} title={wide ? formatWhen(item.mtime) : undefined}>{whenOf(item.mtime)}</span>
      </button>
    </div>
  );
});

/** Its page is on the way. */
export function Pending({ index, need }: { index: number; need: (index: number) => void }) {
  useEffect(() => {
    const timer = window.setTimeout(() => need(index), PASSING);
    return () => clearTimeout(timer);
  }, [index, need]);
  return <div className={css.pending} aria-hidden="true"><i /><i /></div>;
}

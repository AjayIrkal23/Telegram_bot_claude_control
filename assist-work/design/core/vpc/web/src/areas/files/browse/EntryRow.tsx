import { IconCheck } from '@tabler/icons-react';
import { useEffect } from 'react';
import { formatWhen } from '../../../core/index.ts';
import { useLongPress } from '../hooks/useLongPress.ts';
import { iconOf, noteOf, sizeOf } from '../lib/words.ts';
import type { Item } from '../types/files.ts';
import css from './entry.module.css';

const PASSING = 100;                    // ms that a page has to be on view before it is asked for: he may only be on his way through

export type EntryRowProps = {
  item: Item; index: number; wide: boolean; chosen: boolean; choosing: boolean; need: (index: number) => void;
  onOpen: (item: Item) => void; onChoose: (item: Item) => void; onMenu: (item: Item) => void;
};

/** One file or folder. A tap opens it, or marks it while others are marked; the icon and a long press always mark. */
export function EntryRow({ item, index, wide, chosen, choosing, need, onOpen, onChoose, onMenu }: EntryRowProps) {
  const Icon = chosen ? IconCheck : iconOf(item.name, item.type);
  const press = useLongPress({ onTap: () => (choosing ? onChoose(item) : onOpen(item)), onLong: () => onChoose(item), onMenu: () => onMenu(item) });
  useEffect(() => need(index), [need, index]);
  return (
    <div className={css.entry} data-chosen={chosen || undefined} data-hidden={item.name.startsWith('.') || undefined}>
      <button type="button" role="checkbox" aria-checked={chosen} aria-label={`Select ${item.name}`} className={css.mark} data-type={item.type} onClick={() => onChoose(item)}>
        <Icon size={22} stroke={1.7} aria-hidden="true" />
      </button>
      <button type="button" className={css.open} aria-label={item.type === 'dir' ? `${item.name}, folder` : item.name} {...press}>
        <span className={css.name} data-cut title={item.name}>{item.name}</span>
        {wide ? (
          <>
            <span className={css.cell} data-end>{sizeOf(item)}</span>
            <span className={css.cell}>{formatWhen(item.mtime)}</span>
          </>
        ) : <span className={css.note} data-cut>{noteOf(item)}</span>}
      </button>
    </div>
  );
}

/** Its page is on the way. */
export function Pending({ index, need }: { index: number; need: (index: number) => void }) {
  useEffect(() => {
    const timer = window.setTimeout(() => need(index), PASSING);
    return () => clearTimeout(timer);
  }, [index, need]);
  return <div className={css.pending} aria-hidden="true"><i /><i /></div>;
}

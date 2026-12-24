import { IconPin, IconPinFilled, IconX } from '@tabler/icons-react';
import { useCallback, useDeferredValue, useEffect, useRef, useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { SearchField } from '../kit/SearchField.tsx';
import { getLinks } from '../state/app.ts';
import { go } from '../state/nav.ts';
import { getPref, setPref, usePref } from '../state/prefs.ts';
import { useBackButton } from '../telegram/buttons.ts';
import type { Pc } from '../types/pc.ts';
import { closeSearch, searchName, searchOpen } from './open.ts';
import { search, type Item, type Kind } from './rank.ts';
import { RowValue } from './RowValue.tsx';
import css from './search.module.css';
import { usePcItems } from './useItems.ts';

const CHIPS: { id: Kind | 'all'; label: string }[] = [
  { id: 'all', label: 'All' }, { id: 'settings', label: 'Settings' }, { id: 'actions', label: 'Actions' }, { id: 'apps', label: 'Apps' }, { id: 'files', label: 'Files' },
];
const RECENT = 8;
const USES_KEPT = 200;

/** Stands over the page and closes with Back. The field is at the thumb on a phone and on top elsewhere. */
export function SearchPage() {
  return searchOpen.use() ? <Open /> : null;
}

function Open() {
  const box = useRef<HTMLDialogElement>(null);
  const [text, setText] = useState('');
  const [kind, setKind] = useState<Kind | 'all'>('all');
  const [at, setAt] = useState(0);
  const uses = usePref<Record<string, number>>('search.uses', {});
  const recent = usePref<string[]>('search.recent', []);
  const pins = usePref<string[]>('search.pins', []);
  const query = useDeferredValue(text);
  const [parts, setParts] = useState<Record<string, Item[]>>({});
  const links = getLinks();
  const items = links.flatMap((link) => parts[link.pc.name] ?? []);
  const collect = useCallback((pc: string, list: Item[]) => setParts((old) => ({ ...old, [pc]: list })), []);
  const named = (key: string) => items.filter((item) => `${item.pc} ${item.key}` === key);
  const fits = (item: Item) => kind === 'all' || item.kind === kind;
  const found = query.trim() ? search(items.filter(fits), query, uses) : [];
  const files = kind === 'files' ? links.map(({ pc }): Item => ({
    key: 'files', pc: pc.name, kind: 'files', label: `Search the files of ${pc.name}`, words: '', trail: 'Files', path: [pc.name, 'files'],
  })) : [];
  const pinned = query.trim() ? [] : pins.flatMap(named).filter(fits);
  const last = query.trim() ? [] : recent.filter((key) => !pins.includes(key)).flatMap(named).filter(fits);
  const shown = [...files, ...found, ...pinned, ...last];
  const close = () => closeSearch();
  useBackButton(close);
  useEffect(() => {
    const element = box.current!;
    if (!element.open) element.showModal();
    element.querySelector('input')?.focus();
    return () => element.close();
  }, []);
  useEffect(() => setAt(0), [query, kind]);

  const open = (item: Item | undefined) => {
    if (!item || item.absent) return;
    const key = `${item.pc} ${item.key}`;
    if (item.kind !== 'files') {
      setPref('search.recent', [key, ...recent.filter((other) => other !== key)].slice(0, RECENT));
      const counted = { ...getPref<Record<string, number>>('search.uses', {}), [item.key]: (uses[item.key] ?? 0) + 1 };
      setPref('search.uses', Object.fromEntries(Object.entries(counted).sort((a, b) => b[1] - a[1]).slice(0, USES_KEPT)));
    }
    close();
    go(item.path);
  };
  const pin = (item: Item) => {
    const key = `${item.pc} ${item.key}`;
    setPref('search.pins', pins.includes(key) ? pins.filter((other) => other !== key) : [...pins, key]);
  };
  const move = (event: React.KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step || !shown.length) return;
    event.preventDefault();
    setAt((now) => (now + step + shown.length) % shown.length);
  };
  const list = (title: string, part: Item[], from: number) => part.length > 0 && (
    <section aria-label={title || 'Results'}>
      {title && <h2>{title}</h2>}
      <ul>
        {part.map((item, i) => (
          <Hit key={`${item.pc}${item.key}`} item={item} here={from + i === at} pinned={pins.includes(`${item.pc} ${item.key}`)}
            onOpen={() => open(item)} onPin={() => pin(item)} />
        ))}
      </ul>
    </section>
  );
  return (
    <dialog ref={box} className={css.page} aria-label="Search" onKeyDown={move} onCancel={(event) => { event.preventDefault(); close(); }}
      onPointerDown={(event) => { if (event.target === box.current) close(); }}>
      {links.map(({ pc }) => <Source key={pc.name} pc={pc} text={query} onItems={collect} />)}
      <div className={css.box}>
        <div className={css.results}>
          {list('', files, 0)}
          {list('', found, files.length)}
          {list('Pinned', pinned, files.length)}
          {list('Recent', last, files.length + pinned.length)}
          {!shown.length && <p className={css.none}>{query.trim() ? `Nothing called "${query.trim()}".` : 'Settings, actions, programs, services and networks of your PCs.'}</p>}
        </div>
        <div className={css.field}>
          <div className={css.chips} role="group" aria-label="What to look for">
            {CHIPS.map(({ id, label }) => <button key={id} type="button" aria-pressed={kind === id} onClick={() => setKind(id)}>{label}</button>)}
          </div>
          <div className={css.line}>
            <SearchField value={text} onChange={setText} placeholder={searchName()} onSubmit={() => open(shown[at])} />
            <Button kind="plain" icon={IconX} label="Close" onClick={close} />
          </div>
        </div>
      </div>
    </dialog>
  );
}

/** What one PC has to offer; a component, because there may be any number of PCs. */
function Source({ pc, text, onItems }: { pc: Pc; text: string; onItems: (pc: string, items: Item[]) => void }) {
  const items = usePcItems(pc, true, text);
  useEffect(() => onItems(pc.name, items), [pc.name, items, onItems]);
  return null;
}

function Hit({ item, here, pinned, onOpen, onPin }: { item: Item; here: boolean; pinned: boolean; onOpen: () => void; onPin: () => void }) {
  const row = useRef<HTMLLIElement>(null);
  const pc = getLinks().find((link) => link.pc.name === item.pc)!.pc;
  useEffect(() => { if (here) row.current?.scrollIntoView?.({ block: 'nearest' }); }, [here]);
  return (
    <li ref={row} data-here={here || undefined} data-absent={item.absent ? true : undefined}>
      <PcScope pc={pc} className={css.hit}>
        <button type="button" className={css.open} aria-disabled={item.absent ? true : undefined} onClick={onOpen}>
          <PcBadge size={28} />
          <span data-cut><b>{item.label}</b><small>{item.absent ?? item.trail}</small></span>
        </button>
        {item.row && !item.absent && <RowValue panel={item.row.panel} id={item.row.id} />}
        {item.kind !== 'files' && (
          <Button kind="plain" icon={pinned ? IconPinFilled : IconPin} label={pinned ? `Unpin ${item.label}` : `Pin ${item.label}`} onClick={onPin} />
        )}
      </PcScope>
    </li>
  );
}

import { IconPin, IconPinFilled } from '@tabler/icons-react';
import { startTransition, useCallback, useDeferredValue, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { requestUnlock } from '../act/unlock.tsx';
import { Button } from '../kit/Button.tsx';
import { PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { SearchField } from '../kit/SearchField.tsx';
import { Boundary } from '../shell/Boundary.tsx';
import { getLinks } from '../state/app.ts';
import { useLinkState } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { getPref, setPref, usePref } from '../state/prefs.ts';
import { useBackButton } from '../telegram/buttons.ts';
import type { Link } from '../types/link.ts';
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
const NONE: string[] = [];          // always the same one: a new array would be read as a change
const PREF_LENGTH = 4000;           // of one preference (`vpc.prefs.set`)

const keyOf = (item: Item) => `${item.pc} ${item.key}`;

/** One use more, and of the others the most used, as many as fit into the preference. */
function counted(uses: Record<string, number>, key: string): Record<string, number> {
  const kept = Object.entries({ ...uses, [key]: (uses[key] ?? 0) + 1 }).sort((a, b) => Number(b[0] === key) - Number(a[0] === key) || b[1] - a[1]);
  while (JSON.stringify(Object.fromEntries(kept)).length > PREF_LENGTH) kept.pop();
  return Object.fromEntries(kept);
}

/** Stands over the page and closes with Back. The field is at the thumb on a phone and on top elsewhere. */
export function SearchPage() {
  return searchOpen.use() ? <Boundary><Open /></Boundary> : null;
}

function Open() {
  const box = useRef<HTMLDialogElement>(null);
  const beside = useRef(false);
  const [text, setText] = useState('');
  const [kind, setKind] = useState<Kind | 'all'>('all');
  const [chosen, setChosen] = useState<string | null>(null);
  const uses = usePref<Record<string, number>>('search.uses', {});
  const recent = usePref<string[]>('search.recent', NONE);
  const pins = usePref<string[]>('search.pins', NONE);
  const query = useDeferredValue(text);
  const [parts, setParts] = useState<Record<string, { items: Item[]; missed: boolean }>>({});
  const links = getLinks();
  const items = links.flatMap((link) => parts[link.pc.name]?.items ?? []);
  // A transition for the same reason as on Home: many values at once would end the app.
  const collect = useCallback((pc: string, list: Item[], unread: boolean) => startTransition(() => setParts((old) => ({ ...old, [pc]: { items: list, missed: unread } }))), []);
  const named = (key: string) => items.filter((item) => keyOf(item) === key);
  const fits = (item: Item) => kind === 'all' || item.kind === kind;
  const find = (what: string) => (what.trim() ? search(items.filter(fits), what, uses) : []);
  const found = find(query);
  const files = kind === 'files' ? links.map(({ pc }): Item => ({
    key: 'files', pc: pc.name, kind: 'files', label: `Search the files of ${pc.name}`, words: '', trail: 'Files', path: [pc.name, 'files'],
  })) : [];
  const pinned = query.trim() ? [] : pins.flatMap(named).filter(fits);
  const last = query.trim() ? [] : recent.filter((key) => !pins.includes(key)).flatMap(named).filter(fits);
  const shown = [...files, ...found, ...pinned, ...last];
  // The marked one is known by its name: results that come in later must not put another one under the mark.
  const here = Math.max(0, shown.findIndex((item) => keyOf(item) === chosen));
  const close = () => closeSearch();
  useBackButton(close);
  // A layout effect, as in kit/Sheet: the browser gives the focus back only to a dialog that is closed while it still stands in the page.
  useLayoutEffect(() => {
    const element = box.current!;
    if (!element.open) element.showModal();
    element.querySelector('input')?.focus();
    return () => element.close();
  }, []);
  useEffect(() => setChosen(null), [query, kind]);

  const open = (item: Item | undefined) => {
    if (!item || item.absent) return;
    const key = keyOf(item);
    if (item.kind !== 'files') {
      setPref('search.recent', [key, ...recent.filter((other) => other !== key)].slice(0, RECENT));
      setPref('search.uses', counted(getPref<Record<string, number>>('search.uses', {}), item.key));
    }
    close();
    go(item.path);
  };
  const pin = (item: Item) => {
    const key = keyOf(item);
    setPref('search.pins', pins.includes(key) ? pins.filter((other) => other !== key) : [...pins, key]);
  };
  const move = (event: React.KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step || !shown.length) return;
    event.preventDefault();
    setChosen(keyOf(shown[(here + step + shown.length) % shown.length]));
  };
  const list = (title: string, part: Item[], from: number) => part.length > 0 && (
    <section aria-label={title || 'Results'}>
      {title && <h2>{title}</h2>}
      <ul>
        {part.map((item, i) => (
          <Hit key={keyOf(item)} item={item} here={from + i === here} pinned={pins.includes(keyOf(item))}
            onOpen={() => open(item)} onPin={() => pin(item)} />
        ))}
      </ul>
    </section>
  );
  return (
    <dialog ref={box} className={css.page} aria-label="Search" onKeyDown={move} onCancel={(event) => { event.preventDefault(); close(); }}
      // On the click, not on the press: a search that is gone by then lets the click reach what lay behind it.
      onPointerDown={(event) => { beside.current = event.target === box.current; }}
      onClick={(event) => { if (beside.current && event.target === box.current) close(); }}>
      {links.map(({ pc }) => <Source key={pc.name} pc={pc} text={query} pins={pins} recent={recent} onItems={collect} />)}
      <div className={css.box}>
        <div className={css.results}>
          {query.trim() && links.map((link) => <Unsearched key={link.pc.name} link={link} missed={Boolean(parts[link.pc.name]?.missed)} />)}
          {list('', files, 0)}
          {list('', found, files.length)}
          {list('Pinned', pinned, files.length)}
          {list('Recent', last, files.length + pinned.length)}
          {!shown.length && <p className={css.none}>{query.trim() ? `Nothing called "${query.trim()}".` : `Settings, actions, programs, services and networks of ${links.length === 1 ? links[0].pc.name : 'your PCs'}.`}</p>}
        </div>
        <div className={css.field}>
          <div className={css.chips} role="group" aria-label="What to look for">
            {CHIPS.map(({ id, label }) => <button key={id} type="button" aria-pressed={kind === id} onClick={() => setKind(id)}>{label}</button>)}
          </div>
          <div className={css.line}>
            <SearchField value={text} onChange={setText} placeholder={searchName()} onSubmit={() => open(text === query ? shown[here] : [...files, ...find(text)][0])} />
            <Button kind="plain" onClick={close}>Close</Button>
          </div>
        </div>
      </div>
    </dialog>
  );
}

/** What one PC has to offer; a component, because there may be any number of PCs. */
function Source({ pc, text, pins, recent, onItems }: {
  pc: Pc; text: string; pins: string[]; recent: string[]; onItems: (pc: string, items: Item[], missed: boolean) => void;
}) {
  const own = `${pc.name} `;
  const kept = useMemo(() => [...pins, ...recent].filter((key) => key.startsWith(own)).map((key) => key.slice(own.length)), [pins, recent, own]);
  const { items, missed } = usePcItems(pc, true, text, kept);
  useEffect(() => onItems(pc.name, items, missed), [pc.name, items, missed, onItems]);
  return null;
}

/** Why something of this PC may be missing among the results, and the way to it. */
function Unsearched({ link, missed }: { link: Link; missed: boolean }) {
  const { name } = link.pc;
  const { state, unlocked, ready } = useLinkState(name);
  const rest = ready ? 'only its pages and actions are searched' : 'nothing of it is searched';
  if (state === 'offline') return <p className={css.missed} role="status">{name} does not answer: {rest}.</p>;
  if (state !== 'ready' && state !== 'locked') return null;
  if (!unlocked) {
    return (
      <div className={css.missed}>
        <p role="status">{name} is locked: {rest}.</p>
        <Button onClick={() => { void requestUnlock(link); }}>Unlock {name}</Button>
      </div>
    );
  }
  return missed ? <p className={css.missed} role="status">The settings of {name} could not be searched just now.</p> : null;
}

function Hit({ item, here, pinned, onOpen, onPin }: { item: Item; here: boolean; pinned: boolean; onOpen: () => void; onPin: () => void }) {
  const row = useRef<HTMLLIElement>(null);
  const links = getLinks();
  const pc = links.find((link) => link.pc.name === item.pc)!.pc;
  // In a list of several PCs the sign alone does not say which one: its name stands before the path.
  const where = links.length > 1 ? `${item.pc} · ${item.trail}` : item.trail;
  useEffect(() => { if (here) row.current?.scrollIntoView?.({ block: 'nearest' }); }, [here]);
  return (
    <li ref={row} data-here={here || undefined} data-absent={item.absent ? true : undefined}>
      <PcScope pc={pc} className={css.hit}>
        <button type="button" className={css.open} aria-disabled={item.absent ? true : undefined} onClick={onOpen}>
          <PcBadge size={28} />
          <span data-cut><b>{item.label}</b><small>{item.absent ?? where}</small></span>
        </button>
        {item.row && !item.absent && <RowValue panel={item.row.panel} id={item.row.id} />}
        {item.kind !== 'files' && (
          <Button kind="plain" icon={pinned ? IconPinFilled : IconPin} label={pinned ? `Unpin ${item.label}` : `Pin ${item.label}`} onClick={onPin} />
        )}
      </PcScope>
    </li>
  );
}

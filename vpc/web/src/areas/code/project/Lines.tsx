import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import css from './lines.module.css';

const AROUND = 10;

/**
 * Rows of one height, of which only those in view are drawn, and which are used like the list of an editor: one stop for Tab, arrows inside, Enter opens. `role`
 * "tree" for files, "listbox" for what was found.
 */
export function Lines<T>({ items, label, role, keyOf, chosen, onOpen, onKey, render, state, heading, start, onScroll, className = '' }: {
  items: T[]; label: string; role: 'tree' | 'listbox'; keyOf: (item: T, index: number) => string; chosen?: number;
  onOpen: (item: T) => void; onKey?: (event: KeyboardEvent, item: T) => boolean | void; render: (item: T) => ReactNode;
  /** What a reader has to know of a row: how deep it lies, whether it is open. */
  state?: (item: T) => { level?: number; expanded?: boolean; says?: string }; start?: number; onScroll?: (top: number) => void; className?: string;
  /** A row that only names those below it: no choice, and the arrows step over it. */
  heading?: (item: T) => boolean;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ top: 0, height: 600, row: 0 });
  const [at, setAt] = useState({ index: 0, key: '' });
  const keyAt = (index: number) => (items[index] === undefined ? '' : keyOf(items[index], index));
  // Rows come and go above him, by a folder that he opens or a file that Claude makes: he stays on his own, and at its place when it is gone.
  const same = keyAt(at.index) === at.key ? at.index : items.findIndex((item, i) => keyOf(item, i) === at.key);
  const within = (index: number) => Math.max(0, Math.min(index, items.length - 1));
  /** The nearest choice from `index` on, looking the way that he goes first. */
  const choice = (index: number, way: 1 | -1) => {
    if (heading) for (const step of [way, -way]) for (let i = index; items[i] !== undefined; i += step) if (!heading(items[i])) return i;
    return index;
  };
  const now = choice(within(same < 0 ? at.index : same), 1);
  const goTo =(index: number) => setAt({ index, key: keyAt(index) });
  const look = () => {
    if (!box.current) return;
    const { scrollTop, clientHeight } = box.current;
    const row = parseFloat(getComputedStyle(box.current).lineHeight) || 36;           // the height of a row is the design's: `--row`
    setView({ top: scrollTop, height: clientHeight || 600, row });
  };
  // Only with the height of a row is the list as long as it has to be to be scrolled to a place.
  const measured = view.row > 0;
  useLayoutEffect(() => { if (measured && start && box.current) box.current.scrollTop = start; look(); }, [measured]);
  useEffect(() => { const watch = new ResizeObserver(look); watch.observe(box.current!); return () => watch.disconnect(); }, []);
  const show = (index: number) => {
    const { current } = box;
    if (!current) return;
    if (index * view.row < current.scrollTop) current.scrollTop = index * view.row;
    else if ((index + 1) * view.row > current.scrollTop + current.clientHeight) current.scrollTop = (index + 1) * view.row - current.clientHeight;
  };
  // The list goes to the chosen row when another one is chosen, not when that one has only moved, or comes back with its folder.
  const wanted = chosen !== undefined && chosen >= 0 ? keyAt(chosen) : '';
  const shown = useRef('');
  useEffect(() => { if (measured && wanted && wanted !== shown.current) { shown.current = wanted; goTo(chosen!); show(chosen!); } }, [measured, wanted]);
  const press = (event: KeyboardEvent) => {
    const item = items[now];
    if (!item || event.ctrlKey || event.metaKey || event.altKey) return;
    const to = { ArrowDown: now + 1, ArrowUp: now - 1, Home: 0, End: items.length - 1, PageDown: now + 10, PageUp: now - 10 }[event.key];
    if (to !== undefined) { const next = choice(within(to), to < now ? -1 : 1); goTo(next); show(within(to)); show(next); }        // and the heading above it
    else if (event.key === 'Enter' || event.key === ' ') onOpen(item);
    else if (!onKey?.(event, item)) return;
    event.preventDefault();
    event.stopPropagation();
  };
  const from = measured ? Math.max(0, Math.floor(view.top / view.row) - AROUND) : 0;
  const to = measured ? Math.min(items.length, Math.ceil((view.top + view.height) / view.row) + AROUND) : 0;
  const id = (index: number) => `${label.replace(/\W/g, '-')}-${index}`;
  const Row = role === 'tree' ? 'treeitem' : 'option';
  return (
    <div ref={box} className={`${css.lines} ${className}`} role={role} aria-label={label} tabIndex={0} aria-activedescendant={items.length ? id(now) : undefined} onKeyDown={press}
      onScroll={() => { look(); onScroll?.(box.current?.scrollTop ?? 0); }}>
      <div role="presentation" style={{ height: items.length * view.row }}>
        {items.slice(from, to).map((item, i) => {
          if (heading?.(item)) return <div key={keyOf(item, from + i)} role="presentation" className={css.line} style={{ top: (from + i) * view.row }}>{render(item)}</div>;
          const { level, expanded, says } = state?.(item) ?? {};
          return (
            <div key={keyOf(item, from + i)} id={id(from + i)} role={Row} className={css.line} style={{ top: (from + i) * view.row }} aria-level={level} aria-expanded={expanded} aria-selected={from + i === chosen}
              aria-setsize={items.length} aria-posinset={from + i + 1} data-now={from + i === now || undefined} title={says} onClick={() => { goTo(from + i); onOpen(item); }}>
              {render(item)}
            </div>
          );
        })}
      </div>
    </div>
  );
}

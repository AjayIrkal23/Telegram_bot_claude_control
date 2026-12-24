import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import css from './lines.module.css';

const AROUND = 10;

/**
 * Rows of one height, of which only those in view are drawn, and which are used like the list of an editor: one stop for Tab, arrows inside, Enter opens. `role`
 * "tree" for files, "listbox" for what was found.
 */
export function Lines<T>({ items, label, role, keyOf, chosen, onOpen, onKey, render, state, start, onScroll, className = '' }: {
  items: T[]; label: string; role: 'tree' | 'listbox'; keyOf: (item: T, index: number) => string; chosen?: number;
  onOpen: (item: T) => void; onKey?: (event: KeyboardEvent, item: T) => boolean | void; render: (item: T) => ReactNode;
  /** What a reader has to know of a row: how deep it lies, whether it is open. */
  state?: (item: T) => { level?: number; expanded?: boolean; says?: string }; start?: number; onScroll?: (top: number) => void; className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ top: 0, height: 600, row: 36 });
  const [at, setAt] = useState(0);
  const now = Math.min(at, Math.max(0, items.length - 1));
  const look = () => {
    if (!box.current) return;
    const { scrollTop, clientHeight } = box.current;
    const row = parseFloat(getComputedStyle(box.current).lineHeight) || 36;           // the height of a row is the design's: `--code-row`
    setView({ top: scrollTop, height: clientHeight || 600, row });
  };
  useLayoutEffect(() => { if (start && box.current) box.current.scrollTop = start; look(); }, []);
  useEffect(() => { const watch = new ResizeObserver(look); watch.observe(box.current!); return () => watch.disconnect(); }, []);
  const show = (index: number) => {
    const { current } = box;
    if (!current) return;
    if (index * view.row < current.scrollTop) current.scrollTop = index * view.row;
    else if ((index + 1) * view.row > current.scrollTop + current.clientHeight) current.scrollTop = (index + 1) * view.row - current.clientHeight;
  };
  useEffect(() => { if (chosen !== undefined && chosen >= 0) { setAt(chosen); show(chosen); } }, [chosen]);
  const press = (event: KeyboardEvent) => {
    const item = items[now];
    if (!item || event.ctrlKey || event.metaKey || event.altKey) return;
    const to = { ArrowDown: now + 1, ArrowUp: now - 1, Home: 0, End: items.length - 1, PageDown: now + 10, PageUp: now - 10 }[event.key];
    if (to !== undefined) { const next = Math.min(items.length - 1, Math.max(0, to)); setAt(next); show(next); }
    else if (event.key === 'Enter' || event.key === ' ') onOpen(item);
    else if (!onKey?.(event, item)) return;
    event.preventDefault();
    event.stopPropagation();
  };
  const from = Math.max(0, Math.floor(view.top / view.row) - AROUND);
  const to = Math.min(items.length, Math.ceil((view.top + view.height) / view.row) + AROUND);
  const id = (index: number) => `${label.replace(/\W/g, '-')}-${index}`;
  const Row = role === 'tree' ? 'treeitem' : 'option';
  return (
    <div ref={box} className={`${css.lines} ${className}`} role={role} aria-label={label} tabIndex={0} aria-activedescendant={items.length ? id(now) : undefined} onKeyDown={press}
      onScroll={() => { look(); onScroll?.(box.current?.scrollTop ?? 0); }}>
      <div role="presentation" style={{ height: items.length * view.row }}>
        {items.slice(from, to).map((item, i) => {
          const { level, expanded, says } = state?.(item) ?? {};
          return (
            <div key={keyOf(item, from + i)} id={id(from + i)} role={Row} className={css.line} style={{ top: (from + i) * view.row }} aria-level={level} aria-expanded={expanded} aria-selected={from + i === chosen}
              aria-setsize={items.length} aria-posinset={from + i + 1} data-now={from + i === now || undefined} title={says} onClick={() => { setAt(from + i); onOpen(item); }}>
              {render(item)}
            </div>
          );
        })}
      </div>
    </div>
  );
}

import { useRef, useState, type PointerEvent, type UIEvent } from 'react';
import { haptic, KeyRow } from '../../../core/index.ts';
import { useKeyRow } from '../lib/kept.ts';
import type { Stage, StageState } from '../stage.ts';
import css from './keys.module.css';
import { bytesOf, keyOf, type RowKey } from './keys.ts';

const HOLD_MS = 600;
const STILL = 10;
const SIDE_BY_SIDE = 8;

export type KeyBarProps = {
  stage: Stage | null; state: StageState | null;
  /** What a key does in the page, and a Tab while a line is being written. */
  onDoes: (what: NonNullable<RowKey['does']>) => void; onKey: (key: RowKey) => void; onEdit: () => void;
};

/** His key row: the first page, and after it the second, eight keys on view at a time. A held key opens the sheet that arranges them. */
export function KeyBar({ stage, state, onDoes, onKey, onEdit }: KeyBarProps) {
  const [pages] = useKeyRow();
  const held = useRef<{ timer: number; x: number; y: number } | null>(null);
  const opened = useRef(false);
  const keys = [...pages.first, ...pages.second].map((id) => keyOf(id)!);
  const views = Math.ceil(keys.length / SIDE_BY_SIDE);
  const [view, setView] = useState(0);
  const scrolled = ({ target }: UIEvent) => {
    const { scrollLeft, scrollWidth, clientWidth } = target as HTMLElement;
    if (scrollWidth > clientWidth) setView(Math.round((scrollLeft / (scrollWidth - clientWidth)) * (views - 1)));
  };
  const drop = () => { clearTimeout(held.current?.timer); held.current = null; };
  const down = (event: PointerEvent) => {
    drop();
    opened.current = false;
    const label = (event.target as Element).closest('button')?.getAttribute('aria-label');
    // A key that repeats while it is held keeps doing that; it is arranged in the sheet.
    if (!label || keys.find(({ name }) => name === label)?.repeat) return;
    held.current = { x: event.clientX, y: event.clientY, timer: window.setTimeout(() => { opened.current = true; haptic('medium'); onEdit(); }, HOLD_MS) };
  };
  const move = (event: PointerEvent) => { if (held.current && Math.hypot(event.clientX - held.current.x, event.clientY - held.current.y) > STILL) drop(); };
  const press = (id: string) => {
    const key = keyOf(id)!;
    if (key.does === 'ctrl' || key.does === 'alt') stage?.latch(key.does);
    else if (key.does) onDoes(key.does);
    else onKey(key);
  };
  return (
    <div className={css.bar} onPointerDownCapture={down} onPointerMoveCapture={move} onPointerUpCapture={drop} onPointerCancelCapture={drop} onScrollCapture={scrolled}
      onClickCapture={(event) => { if (opened.current) { opened.current = false; event.stopPropagation(); } }}>
      <KeyRow label="Keys" keys={keys.map(({ id, label, name, repeat, does }) => ({
        id, label, name, repeat, ...(does === 'ctrl' || does === 'alt' ? { latched: state?.[does] ?? false } : {}),
      }))} onKey={press} />
      {views > 1 && <span className={css.views} aria-hidden="true">{Array.from({ length: views }, (_, i) => <i key={i} data-on={i === view || undefined} />)}</span>}
    </div>
  );
}

/** Sends a key of the row as it stands, with the held Ctrl and Alt. */
export function sendKey(stage: Stage, key: RowKey): void {
  stage.put(bytesOf(key, stage.takeHeld(), stage.arrows));
}

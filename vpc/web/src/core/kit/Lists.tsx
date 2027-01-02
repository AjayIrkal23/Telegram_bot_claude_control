import qrcode from 'qrcode-generator';
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { haptic } from '../telegram/haptic.ts';
import type { IconType } from '../types/area.ts';
import css from './lists.module.css';

const AROUND = 8;

export type VirtualListProps<T> = {
  items: T[]; rowHeight: number; render: (item: T, index: number) => ReactNode; keyOf: (item: T, index: number) => string | number; label: string;
  /** Stays at the end while new rows come, until he scrolls up: a log. */
  follow?: boolean; className?: string;
};

/** How much larger than usual he has set the text. */
const larger = (): number => (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) / 16;

/** Draws only the rows in view, for lists of thousands. Every row has the same height (`usual`, more with a larger font), and the list
 *  scrolls inside its own box. */
export function VirtualList<T>({ items, rowHeight: usual, render, keyOf, label, follow, className = '' }: VirtualListProps<T>) {
  const box = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ top: 0, height: 600, scale: 1 });
  const rowHeight = Math.round(usual * view.scale);
  const atEnd = useRef(true);
  const look = () => {
    if (!box.current) return;                  // its size is still reported once after React has taken the list away
    const { scrollTop, clientHeight, scrollHeight } = box.current;
    const scale = larger();
    atEnd.current = scrollTop + clientHeight >= scrollHeight - usual * scale;
    setView({ top: scrollTop, height: clientHeight || 600, scale });
  };
  const toEnd = () => { if (box.current) box.current.scrollTop = box.current.scrollHeight; };
  const following = useRef(follow);
  following.current = follow;
  useEffect(() => {
    const resized = () => {
      if (following.current && atEnd.current) toEnd();       // before the look: a box that got lower, by the keyboard, is not at its end any more
      look();
    };
    resized();
    const watch = new ResizeObserver(resized);
    watch.observe(box.current!);
    return () => watch.disconnect();
  }, []);
  useEffect(() => { if (follow && atEnd.current) toEnd(); }, [items, follow, rowHeight]);
  const from = Math.max(0, Math.floor(view.top / rowHeight) - AROUND);
  const to = Math.min(items.length, Math.ceil((view.top + view.height) / rowHeight) + AROUND);
  return (
    <div ref={box} className={`${css.list} ${className}`} role="list" aria-label={label} tabIndex={0} onScroll={look}>
      <div style={{ height: items.length * rowHeight }}>
        {items.slice(from, to).map((item, i) => (
          <div key={keyOf(item, from + i)} role="listitem" aria-setsize={items.length} aria-posinset={from + i + 1}
            style={{ position: 'absolute', top: (from + i) * rowHeight, height: rowHeight, left: 0, right: 0 }}>
            {render(item, from + i)}
          </div>
        ))}
      </div>
    </div>
  );
}

export type Key = {
  id: string; label: string; icon?: IconType; name?: string;
  /** `once`: for the next key; `locked`: until it is tapped again. */
  latched?: false | 'once' | 'locked';
  /** Goes on while it is held: arrows. */
  repeat?: boolean; wide?: boolean;
};

const REPEAT_AFTER_MS = 400;
const REPEAT_MS = 60;

/** Keys above the phone's keyboard. A tap never takes the focus, so the keyboard stays open. */
export function KeyRow({ keys, onKey, label = 'Keys' }: { keys: Key[]; onKey: (id: string) => void; label?: string }) {
  const timer = useRef(0);
  const stop = () => clearTimeout(timer.current);
  useEffect(() => stop, []);
  const press = (key: Key) => { haptic('light'); onKey(key.id); };
  const hold = (key: Key) => {
    if (!key.repeat) return;
    stop();                                    // of two that are held only the last goes on, else the first would do so for ever
    press(key);
    const again = () => { onKey(key.id); timer.current = window.setTimeout(again, REPEAT_MS); };
    timer.current = window.setTimeout(again, REPEAT_AFTER_MS);
  };
  return (
    <div className={css.keys} role="toolbar" aria-label={label} data-sideways>
      {keys.map((key) => (
        <button key={key.id} type="button" aria-label={key.name ?? (key.icon ? key.label : undefined)} data-wide={key.wide || undefined}
          aria-pressed={key.latched === undefined ? undefined : Boolean(key.latched)} data-latched={key.latched || undefined}
          onPointerDown={(event) => { event.preventDefault(); hold(key); }} onPointerUp={stop} onPointerLeave={stop} onPointerCancel={stop}
          // A key that repeats was pressed by the pointer already; `detail` 0 is the keyboard. The others wait for the
          // click, so that sliding the row sideways presses nothing.
          onClick={(event) => { if (!key.repeat || event.detail === 0) press(key); }}
          onContextMenu={(event) => event.preventDefault()}>
          {key.icon ? <key.icon size={20} stroke={1.8} aria-hidden="true" /> : key.label}
        </button>
      ))}
    </div>
  );
}

/** Draws a QR code from a text, dark on light in both themes: scanners need that. */
export function QrCode({ text, size = 200, label = 'QR code' }: { text: string; size?: number; label?: string }) {
  const { path, count } = useMemo(() => {
    const code = qrcode(0, 'M');
    code.addData(String.fromCharCode(...new TextEncoder().encode(text)));        // it keeps one byte of each character; phones read UTF-8
    code.make();
    const count = code.getModuleCount();
    let path = '';
    for (let y = 0; y < count; y += 1) for (let x = 0; x < count; x += 1) if (code.isDark(y, x)) path += `M${x} ${y}h1v1h-1z`;
    return { path, count };
  }, [text]);
  return (
    <svg className={css.qr} width={size} height={size} viewBox={`-4 -4 ${count + 8} ${count + 8}`} role="img" aria-label={label} shapeRendering="crispEdges">
      <path fill="#fff" d={`M-4 -4h${count + 8}v${count + 8}h-${count + 8}z`} />
      <path fill="#000" d={path} />
    </svg>
  );
}

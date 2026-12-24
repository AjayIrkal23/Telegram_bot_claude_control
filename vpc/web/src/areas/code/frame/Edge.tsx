import { useRef, type KeyboardEvent, type PointerEvent } from 'react';
import css from './frame.module.css';

/**
 * An edge that he can draw, with the mouse, a finger, or the arrow keys; Home puts it back. `size` is what it says and changes: a part of the room, or rem.
 * `along`: x moves to the sides, y up and down. `from` end: what grows lies behind the edge.
 */
export function Edge({ label, along, size, least, most, usual, step, from = 'start', unit, onSize }: {
  label: string; along: 'x' | 'y'; size: number; least: number; most: number; usual: number; step: number; from?: 'start' | 'end'; unit: 'part' | 'rem'; onSize: (size: number) => void;
}) {
  const drags = useRef(false);
  const set = (next: number) => onSize(Math.min(most, Math.max(least, next)));
  const start = (event: PointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    drags.current = true;
    try { event.currentTarget.setPointerCapture(event.pointerId); } catch { /* the finger has gone already */ }
  };
  const move = (event: PointerEvent<HTMLDivElement>) => {
    if (!drags.current) return;
    const box = event.currentTarget.parentElement!.getBoundingClientRect();
    const at = along === 'x' ? event.clientX - box.left : event.clientY - box.top;
    const whole = along === 'x' ? box.width : box.height;
    const px = from === 'start' ? at : whole - at;
    set(unit === 'part' ? px / whole : px / (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16));
  };
  const end = () => { drags.current = false; };
  const press = (event: KeyboardEvent) => {
    const way = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[event.key];
    if (way === undefined && event.key !== 'Home') return;
    event.preventDefault();
    set(way === undefined ? usual : size + way * step * (from === 'start' ? 1 : -1));
  };
  return (
    <div className={css.edge} data-along={along} role="separator" tabIndex={0} aria-label={label} aria-orientation={along === 'x' ? 'vertical' : 'horizontal'}
      aria-valuenow={Math.round(unit === 'part' ? size * 100 : size)} aria-valuemin={Math.round(unit === 'part' ? least * 100 : least)} aria-valuemax={Math.round(unit === 'part' ? most * 100 : most)}
      onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end} onDoubleClick={() => set(usual)} onKeyDown={press} />
  );
}

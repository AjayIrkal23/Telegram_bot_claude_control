import { useRef, type KeyboardEvent, type PointerEvent } from 'react';
import css from './desk.module.css';
import { LEAST } from './desk.ts';

const STEP = 0.05;

/** The edge between two terminals. It can be dragged, also with the arrow keys, and Home puts it into the middle. */
export function Edge({ way, part, onMove }: { way: 'beside' | 'below'; part: number; onMove: (part: number) => void }) {
  const drags = useRef(false);
  const set = (next: number) => onMove(Math.min(1 - LEAST, Math.max(LEAST, next)));
  const start = (event: PointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    drags.current = true;
    try { event.currentTarget.setPointerCapture(event.pointerId); } catch { /* the finger has gone already */ }
  };
  const move = (event: PointerEvent<HTMLDivElement>) => {
    if (!drags.current) return;
    const box = event.currentTarget.parentElement!.getBoundingClientRect();
    set(way === 'beside' ? (event.clientX - box.left) / box.width : (event.clientY - box.top) / box.height);
  };
  const end = () => { drags.current = false; };
  const press = (event: KeyboardEvent) => {
    const step = { ArrowLeft: -STEP, ArrowUp: -STEP, ArrowRight: STEP, ArrowDown: STEP }[event.key];
    if (step === undefined && event.key !== 'Home') return;
    event.preventDefault();
    set(step === undefined ? 0.5 : part + step);
  };
  return (
    <div className={css.edge} data-way={way} role="separator" tabIndex={0} aria-label="Size of the two terminals" aria-orientation={way === 'beside' ? 'vertical' : 'horizontal'}
      aria-valuenow={Math.round(part * 100)} aria-valuemin={LEAST * 100} aria-valuemax={(1 - LEAST) * 100}
      onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end} onDoubleClick={() => set(0.5)} onKeyDown={press} />
  );
}

import { useState, type KeyboardEvent, type PointerEvent } from 'react';
import { setPref, usePref } from '../../../core/index.ts';
import css from './panes.module.css';

const SPLIT = 'files.split';
const [LEAST, MOST] = [0.3, 0.7];

/** How wide the left list is, as a part of both, and the edge with which he changes it: the mouse, a finger or the arrow keys; two clicks put it back. */
export function useSplit(): { split: number; edge: { split: number; onMove: (to: number) => void; onEnd: (to?: number) => void } } {
  const kept = usePref(SPLIT, 0.5);
  const [moving, setMoving] = useState<number | null>(null);
  const good = (to: number) => Math.min(MOST, Math.max(LEAST, to));
  const split = moving ?? good(Number(kept) || 0.5);
  return { split, edge: { split, onMove: (to) => setMoving(good(to)), onEnd: (to = split) => { setMoving(null); if (to !== kept) setPref(SPLIT, good(to)); } } };
}

export function Edge({ split, onMove, onEnd }: ReturnType<typeof useSplit>['edge']) {
  const [held, setHeld] = useState(false);
  const start = (event: PointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    setHeld(true);
    try { event.currentTarget.setPointerCapture(event.pointerId); } catch { /* the finger has gone already */ }
  };
  const move = (event: PointerEvent<HTMLDivElement>) => {
    if (!held) return;
    const box = event.currentTarget.parentElement!.getBoundingClientRect();
    onMove((event.clientX - box.left) / box.width);
  };
  const end = () => { if (held) { setHeld(false); onEnd(); } };
  const press = (event: KeyboardEvent) => {
    const way = { ArrowLeft: -0.05, ArrowRight: 0.05 }[event.key];
    if (!way) return;
    event.preventDefault();
    onEnd(split + way);
  };
  return (
    <div className={css.edge} role="separator" tabIndex={0} aria-label="Width of the lists" aria-orientation="vertical" data-held={held || undefined}
      aria-valuenow={Math.round(split * 100)} aria-valuemin={LEAST * 100} aria-valuemax={MOST * 100}
      onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end} onDoubleClick={() => onEnd(0.5)} onKeyDown={press} />
  );
}

import type { CSSProperties, ReactNode } from 'react';
import { PcContext, usePc, usePcs } from '../state/hooks.ts';
import type { Pc } from '../types/pc.ts';
import css from './pc.module.css';

/** Everything inside belongs to this PC: its hooks ask it. */
export function PcScope({ pc, children, className, style }: { pc: Pc; children: ReactNode; className?: string; style?: CSSProperties }) {
  return (
    <PcContext value={pc.name}>
      <div data-pc={pc.name} className={className} style={style}>{children}</div>
    </PcContext>
  );
}

/** The sign of a PC: a filled disc or an outlined square, with its letter. No colour says which PC it is; its name stands beside it in words. */
export function PcBadge({ pc, size = 32 }: { pc?: Pc; size?: number }) {
  const own = usePc();
  const all = usePcs();
  const shown = pc ?? own;
  // Two PCs with one letter each carry the first two of their names (ui-shell 7.2).
  const two = all.some((other) => other.name !== shown.name && other.letter === shown.letter);
  const letters = two ? [...shown.name.replace(/[^\p{L}\p{N}]/gu, '')].slice(0, 2).join('') : shown.letter;
  return (
    <span className={css.badge} data-shape={shown.shape} data-two={two || undefined} aria-hidden="true" style={{ '--size': `${size}px` } as CSSProperties}>
      {two ? letters.charAt(0).toUpperCase() + letters.slice(1).toLowerCase() : letters}
    </span>
  );
}

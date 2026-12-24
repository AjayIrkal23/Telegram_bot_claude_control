import type { CSSProperties, ReactNode } from 'react';
import { PcContext, usePc } from '../state/hooks.ts';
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
  const shown = pc ?? own;
  return (
    <span className={css.badge} data-shape={shown.shape} aria-hidden="true" style={{ '--size': `${size}px` } as CSSProperties}>{shown.letter}</span>
  );
}

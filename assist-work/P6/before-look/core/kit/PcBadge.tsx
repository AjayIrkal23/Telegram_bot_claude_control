import type { CSSProperties, ReactNode } from 'react';
import { PcContext, usePc } from '../state/hooks.ts';
import type { Pc, Session } from '../types/pc.ts';
import css from './pc.module.css';

/** The colours of a PC as CSS variables; `styles/tokens.css` picks the light or the dark ones. */
export const pcColors = ({ line }: Pc) => ({
  '--pc-fill': line.fill, '--pc-on-fill': line.on_fill, '--pc-light': line.light, '--pc-rail': line.rail, '--pc-dark': line.dark,
}) as CSSProperties;

/** Everything inside belongs to this PC: its hooks ask it, and it wears its colours. */
export function PcScope({ pc, children, className, style }: { pc: Pc; children: ReactNode; className?: string; style?: CSSProperties }) {
  return (
    <PcContext value={pc.name}>
      <div data-pc={pc.name} className={className} style={{ ...pcColors(pc), ...style }}>{children}</div>
    </PcContext>
  );
}

/** The mark of a PC: shape, letter and colour together, never the colour alone. */
export function PcBadge({ pc, size = 32 }: { pc?: Pc; size?: number }) {
  const own = usePc();
  const shown = pc ?? own;
  return (
    <span className={css.badge} data-shape={shown.shape} aria-hidden="true"
      style={{ '--size': `${size}px`, background: shown.line.fill, color: shown.line.on_fill } as CSSProperties}>
      {shown.letter}
    </span>
  );
}

const LAMP = { ready: 'online', locked: 'online', connecting: 'connecting', offline: 'offline', unpaired: 'not connected' };

/** Filled: online. Half: connecting. Hollow: offline. No green and no red. */
export function Lamp({ state }: { state: Session['state'] }) {
  return <span className={css.lamp} data-state={LAMP[state].replace(' ', '-')} role="img" aria-label={LAMP[state]} />;
}

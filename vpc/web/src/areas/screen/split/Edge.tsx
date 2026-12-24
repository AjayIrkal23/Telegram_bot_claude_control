import { useRef, type KeyboardEvent, type PointerEvent, type RefObject } from 'react';
import css from './edge.module.css';

export type EdgeHandlers = {
  start(): void;
  /** Where the edge stands now, on the page. */
  move(x: number, y: number): void;
  end(): void;
  step(larger: boolean): void;
  /** Back to the default. */
  usual(): void;
};
export type EdgeProps = {
  handlers: RefObject<EdgeHandlers>; label: string; value: number; least: number; most: number;
  /** `sideways`: it moves left and right. */
  sideways: boolean;
  /** For a mouse: a narrow strip that takes no click from the picture. */
  slim?: boolean;
};

const DOUBLE_MS = 350;
const STILL = 6;

/** A line that can be dragged. It keeps the finger that began on it: nothing of that reaches the picture or the mouse area. */
export function Edge({ handlers, label, value, least, most, sideways, slim }: EdgeProps) {
  const drag = useRef<{ id: number; dx: number; dy: number; x: number; y: number; far: boolean } | null>(null);
  const tapped = useRef(-Infinity);
  const down = (event: PointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    if (drag.current || event.button > 0) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
    const { clientX: x, clientY: y } = event;
    drag.current = { id: event.pointerId, dx: left + width / 2 - x, dy: top + height / 2 - y, x, y, far: false };
  };
  const move = (event: PointerEvent) => {
    const now = drag.current;
    if (!now || event.pointerId !== now.id) return;
    if (!now.far) {
      if (Math.abs(sideways ? event.clientX - now.x : event.clientY - now.y) < STILL) return;
      now.far = true;
      handlers.current.start();
    }
    handlers.current.move(event.clientX + now.dx, event.clientY + now.dy);
  };
  const up = (event: PointerEvent) => {
    const now = drag.current;
    if (!now || event.pointerId !== now.id) return;
    drag.current = null;
    if (now.far) { handlers.current.end(); return; }
    const again = event.timeStamp - tapped.current < DOUBLE_MS;
    tapped.current = again ? -Infinity : event.timeStamp;
    if (again && event.type === 'pointerup') handlers.current.usual();
  };
  const press = (event: KeyboardEvent) => {
    const larger = { ArrowUp: true, ArrowLeft: true, ArrowDown: false, ArrowRight: false }[event.key];
    if (larger === undefined && event.key !== 'Home') return;
    event.preventDefault();
    event.stopPropagation();
    if (larger === undefined) handlers.current.usual(); else handlers.current.step(larger);
  };
  return (
    <div className={css.edge} role="separator" tabIndex={0} aria-label={label} aria-orientation={sideways ? 'vertical' : 'horizontal'} aria-valuenow={value}
      aria-valuemin={least} aria-valuemax={most} data-sideways-edge={sideways || undefined} data-slim={slim || undefined}
      onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onLostPointerCapture={up} onKeyDown={press}
      onContextMenu={(event) => event.preventDefault()}>
      <span aria-hidden="true" />
    </div>
  );
}

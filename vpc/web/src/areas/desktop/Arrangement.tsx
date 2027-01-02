import { useRef, useState, type CSSProperties, type PointerEvent } from 'react';
import { moveTo, sizeOf, type Item } from './displayModel.ts';
import type { Monitor } from './types.ts';
import css from './desktop.module.css';

const MOVED = 4;    // px of the finger before it is a drag and not a tap

type Props = {
  items: Item[]; monitors: Monitor[]; layoutMode: number; onChange: (items: Item[]) => void; onOpen: (connector: string) => void;
};

/** The monitors on the desk, to drag; a tap opens one. The same places can be set in its sheet without dragging. */
export function Arrangement({ items, monitors, layoutMode, onChange, onOpen }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<{ connector: string; x: number; y: number; dx: number; dy: number } | null>(null);
  const on = items.filter((item) => item.enabled && !item.mirror_of);
  const sizes = on.map((item) => ({ item, ...sizeOf(item, monitors, layoutMode) }));
  const wide = Math.max(1, ...sizes.map(({ item, w }) => item.x + w));
  const high = Math.max(1, ...sizes.map(({ item, h }) => item.y + h));

  const start = (connector: string) => (event: PointerEvent<HTMLButtonElement>) => {
    event.currentTarget.setPointerCapture?.(event.pointerId);
    setDrag({ connector, x: event.clientX, y: event.clientY, dx: 0, dy: 0 });
  };
  const move = (event: PointerEvent) => {
    if (drag) setDrag({ ...drag, dx: event.clientX - drag.x, dy: event.clientY - drag.y });
  };
  const drop = () => {
    if (!drag) return;
    const item = on.find((one) => one.connector === drag.connector);
    setDrag(null);
    if (!item) return;
    if (Math.abs(drag.dx) < MOVED && Math.abs(drag.dy) < MOVED) { onOpen(item.connector); return; }
    const perPixel = wide / (box.current?.clientWidth || wide);
    onChange(moveTo(items, item.connector, item.x + drag.dx * perPixel, item.y + drag.dy * perPixel, monitors, layoutMode));
  };

  return (
    // `--ratio` limits the width, not the height: a box of another shape would squeeze the monitors and spoil the drag.
    <div ref={box} className={css.desk} style={{ aspectRatio: `${wide} / ${high}`, '--ratio': wide / high } as CSSProperties}>
      {sizes.map(({ item, w, h }) => {
        const monitor = monitors.find((m) => m.connector === item.connector)!;
        const moving = drag?.connector === item.connector;
        // A box cuts a long name: monitors whose names begin alike would all read the same, so each says its connector too.
        const alike = monitors.some((one) => one.connector !== item.connector && one.name.slice(0, 12) === monitor.name.slice(0, 12));
        return (
          <button key={item.connector} type="button" className={css.monitor} data-main={item.primary || undefined}
            style={{
              left: `${(item.x / wide) * 100}%`, top: `${(item.y / high) * 100}%`,
              width: `${(w / wide) * 100}%`, height: `${(h / high) * 100}%`,
              // The one that is dragged lies above the others.
              ...(moving ? { transform: `translate(${drag.dx}px, ${drag.dy}px)`, zIndex: 1 } : {}),
            }}
            onPointerDown={start(item.connector)} onPointerMove={move} onPointerUp={drop} onPointerCancel={() => setDrag(null)}
            onClick={(event) => { if (event.detail === 0) onOpen(item.connector); }}>
            {/* With the connector below it the name has one line, so that both stand in the box also at a large font. */}
            <span data-cut style={alike ? { WebkitLineClamp: 1 } : undefined}>{monitor.name}</span>
            {alike && ' '}{alike && <small>{item.connector}</small>}
          </button>
        );
      })}
    </div>
  );
}

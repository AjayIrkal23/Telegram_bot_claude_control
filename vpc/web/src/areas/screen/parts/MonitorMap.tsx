import { useEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from 'react';
import type { Monitor } from '../types/wire.ts';
import css from './map.module.css';

export const ALL = 'all';

/** The monitors whose name their place cannot hold: measured whenever the map gets another size, as when its sheet opens. */
function useCut(map: RefObject<HTMLDivElement | null>, rows: Monitor[]): string[] {
  const [cut, setCut] = useState<string[]>([]);
  useEffect(() => {
    const look = () => {
      const names = map.current!.querySelectorAll('button > span[data-cut]');          // one for each row, in their order
      setCut(rows.filter((_, i) => names[i].scrollHeight > names[i].clientHeight || names[i].scrollWidth > names[i].clientWidth).map(({ id }) => id));
    };
    const seen = new ResizeObserver(look);
    seen.observe(map.current!);
    look();
    return () => seen.disconnect();
  }, [map, rows]);
  return cut;
}

/** Where each monitor stands on the desk, in parts of the room that all of them take. */
function layout(rows: Monitor[]): { ratio: number; places: { row: Monitor; style: CSSProperties }[] } {
  const [left, top] = [Math.min(...rows.map(({ x }) => x)), Math.min(...rows.map(({ y }) => y))];
  const wide = Math.max(...rows.map(({ x, w }) => x + w)) - left;
  const high = Math.max(...rows.map(({ y, h }) => y + h)) - top;
  const part = (value: number, of: number) => `${(value / of) * 100}%`;
  const place = ({ x, y, w, h }: Monitor) => ({
    '--x': part(x - left, wide), '--y': part(y - top, high), '--w': part(w, wide), '--h': part(h, high), '--shape': w / h,
  }) as CSSProperties;
  return { ratio: wide / high, places: rows.map((row) => ({ row, style: place(row) })) };
}

/** The monitors as they stand on the desk; `draw` fills each place. `piles`: where that would make them tiny, one below the other, the left one first. */
export function Desk({ rows, draw, piles }: { rows: Monitor[]; draw: (row: Monitor) => ReactNode; piles?: boolean }) {
  const { ratio, places } = layout(rows);
  return (
    <div className={css.desk} data-piles={piles || undefined} style={{ '--ratio': ratio } as CSSProperties}>
      {places.map(({ row, style }) => <div key={row.id} className={css.place} data-upright={row.h > row.w || undefined} style={style}>{draw(row)}</div>)}
    </div>
  );
}

/** Chooses one of them, or all at once. */
export function MonitorMap({ rows, chosen, onChoose }: { rows: Monitor[]; chosen: string; onChoose: (id: string) => void }) {
  const map = useRef<HTMLDivElement>(null);
  const cut = useCut(map, rows);
  return (
    <div ref={map} className={css.map} role="group" aria-label="Monitors">
      <Desk rows={rows} draw={({ id, name }) => (
        <button type="button" className={css.monitor} aria-pressed={id === chosen} onClick={() => onChoose(id)} title={name}><span data-cut>{name}</span></button>
      )} />
      {rows.filter(({ id }) => cut.includes(id)).map(({ id, name }) => <p key={id} className={css.whole}>{name}</p>)}
      <button type="button" className={css.all} aria-pressed={chosen === ALL} onClick={() => onChoose(ALL)}>All</button>
    </div>
  );
}

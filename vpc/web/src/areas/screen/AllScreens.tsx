import { useEffect, useRef, useSyncExternalStore } from 'react';
import { ticketSocket, toast, useAct, useLink, usePc, useSession } from '../../core/index.ts';
import { onAway } from './away.ts';
import css from './all.module.css';
import { Desk } from './parts/MonitorMap.tsx';
import { painter } from './picture/engine.ts';
import { Keeper } from './picture/last.ts';
import { SMALL } from './picture/rate.ts';
import type { Monitor } from './types/wire.ts';
import { Viewer } from './viewer.ts';
import { overText } from './words.ts';

/** Every monitor at once, small, as they stand on the desk. Only to look: a tap opens one. */
export function AllScreens({ rows, onMonitor }: { rows: Monitor[]; onMonitor: (id: string) => void }) {
  const main = rows.find(({ primary }) => primary) ?? rows[0];
  return (
    <div className={css.all}>
      <Desk piles rows={rows} draw={(row) => <Small key={row.id} monitor={row} keeps={row.id === main.id} onOpen={() => onMonitor(row.id)} />} />
    </div>
  );
}

/** `keeps`: its picture stands for this PC on Home. */
function Small({ monitor, keeps, onOpen }: { monitor: Monitor; keeps: boolean; onOpen: () => void }) {
  const pc = usePc();
  const link = useLink()!;
  const act = useAct();
  const last = useRef<Keeper>(null);
  const { state, unlocked } = useSession();
  const canvas = useRef<HTMLCanvasElement>(null);
  const viewer = useRef<Viewer>(null);
  viewer.current ??= new Viewer(monitor.id, {
    open: (args, asked) => act('screen.open', args, { quiet: !asked }),
    socket: (ticket) => ticketSocket(pc.name, '/ws/screen', ticket),
    direct: null,                                                    // three more connections for small pictures are not worth their beginning
    rate: () => SMALL,
    paint: (picture) => { if (canvas.current) painter(canvas.current)(picture); last.current?.painted(); },
    pointer: () => {}, held: () => false, release: () => {}, forget: () => {}, warn: (text) => toast(text, 'warn', pc.name),
  });
  const view = useSyncExternalStore(viewer.current.subscribe, viewer.current.get);
  useEffect(() => {
    const mine = viewer.current!;
    const off = onAway((away) => mine.away(away));
    return () => { off(); mine.stop(); };
  }, []);
  useEffect(() => {
    if (!keeps) return undefined;
    const mine = last.current = new Keeper(link, canvas.current!, viewer.current!);
    return () => { mine.stop(); last.current = null; };
  }, [link, keeps]);
  useEffect(() => { void viewer.current!.start(); }, [state, unlocked]);
  return (
    <button type="button" className={css.small} onClick={onOpen} aria-label={`Open ${monitor.name}`}>
      <canvas ref={canvas} width={0} height={0} data-pic data-old={view.phase !== 'live' || undefined} />
      <span className={css.name} data-cut>{monitor.name}</span>
      {view.phase !== 'live' && <span className={css.word} data-cut>{view.over ? overText(view.over, pc.name, view.text) : 'Connecting…'}</span>}
    </button>
  );
}

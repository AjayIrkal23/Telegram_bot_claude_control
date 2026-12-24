import { useEffect, useRef, useSyncExternalStore } from 'react';
import { ticketSocket, toast, useAct, usePc, useSession } from '../../core/index.ts';
import { onAway } from './away.ts';
import css from './all.module.css';
import { Desk } from './parts/MonitorMap.tsx';
import { painter } from './picture/engine.ts';
import { SMALL } from './picture/rate.ts';
import type { Monitor } from './types/wire.ts';
import { Viewer } from './viewer.ts';
import { overText } from './words.ts';

/** Every monitor at once, small, as they stand on the desk. Only to look: a tap opens one. */
export function AllScreens({ rows, onMonitor }: { rows: Monitor[]; onMonitor: (id: string) => void }) {
  return (
    <div className={css.all}>
      <Desk piles rows={rows} draw={(row) => <Small key={row.id} monitor={row} onOpen={() => onMonitor(row.id)} />} />
    </div>
  );
}

function Small({ monitor, onOpen }: { monitor: Monitor; onOpen: () => void }) {
  const pc = usePc();
  const act = useAct();
  const { state, unlocked } = useSession();
  const canvas = useRef<HTMLCanvasElement>(null);
  const viewer = useRef<Viewer>(null);
  viewer.current ??= new Viewer(monitor.id, {
    open: (args, asked) => act('screen.open', args, { quiet: !asked }),
    socket: (ticket) => ticketSocket(pc.name, '/ws/screen', ticket),
    direct: null,                                                    // three more connections for small pictures are not worth their beginning
    rate: () => SMALL,
    paint: (picture) => { if (canvas.current) painter(canvas.current)(picture); },
    pointer: () => {}, held: () => false, release: () => {}, forget: () => {}, warn: (text) => toast(text, 'warn', pc.name),
  });
  const view = useSyncExternalStore(viewer.current.subscribe, viewer.current.get);
  useEffect(() => {
    const mine = viewer.current!;
    const off = onAway((away) => mine.away(away));
    return () => { off(); mine.stop(); };
  }, []);
  useEffect(() => { void viewer.current!.start(); }, [state, unlocked]);
  return (
    <button type="button" className={css.small} onClick={onOpen} aria-label={`Open ${monitor.name}`}>
      <canvas ref={canvas} width={0} height={0} data-old={view.phase !== 'live' || undefined} />
      <span className={css.name} data-cut>{monitor.name}</span>
      {view.phase !== 'live' && <span className={css.word} data-cut>{view.over ? overText(view.over, pc.name, view.text) : 'Connecting…'}</span>}
    </button>
  );
}

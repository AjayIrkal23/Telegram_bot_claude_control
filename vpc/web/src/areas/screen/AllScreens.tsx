import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { ticketSocket, toast, useAct, useLink, usePc, useSession } from '../../core/index.ts';
import { onAway } from './away.ts';
import css from './all.module.css';
import { Desk } from './parts/MonitorMap.tsx';
import { Cover } from './parts/Notices.tsx';
import { painter } from './picture/engine.ts';
import { Keeper } from './picture/last.ts';
import { SMALL } from './picture/rate.ts';
import type { Stage } from './stage.ts';
import type { ViewerState } from './types/view.ts';
import type { Monitor } from './types/wire.ts';
import { BEFORE, Viewer } from './viewer.ts';
import { overText } from './words.ts';

type Tiles = { viewers: Set<Viewer>; tell: (id: string, view: ViewerState) => void };

/** Every monitor at once, small, as they stand on the desk. Only to look: a tap opens one. */
export function AllScreens({ rows, onMonitor }: { rows: Monitor[]; onMonitor: (id: string) => void }) {
  const main = rows.find(({ primary }) => primary) ?? rows[0];
  const [viewers] = useState(() => new Set<Viewer>());
  const [views, setViews] = useState<Record<string, ViewerState>>({});
  const tell = (id: string, view: ViewerState) => setViews((old) => ({ ...old, [id]: view }));
  // Without a single picture (it begins, nobody answers, a lock) it is said once over all of them, with the one next step of the single view.
  const now = rows.map(({ id }) => views[id] ?? BEFORE);
  const said = now.some(({ phase }) => phase === 'live') ? null : now.find(({ phase }) => phase === 'connecting') ?? views[main.id];
  // The cover only ever asks to start again; here that is every picture.
  const every = { viewer: { start: (asked?: boolean) => Promise.all([...viewers].map((one) => one.start(asked))) } } as unknown as Stage;
  return (
    <div className={css.all}>
      <div className={css.room}>
        <Desk piles rows={rows} draw={(row) => (
          <Small key={row.id} monitor={row} keeps={row.id === main.id} quiet={Boolean(said)} tiles={{ viewers, tell }} onOpen={() => onMonitor(row.id)} />
        )} />
      </div>
      {said && <div className={css.said} data-waits={said.phase === 'connecting' || undefined}><Cover stage={every} view={said} /></div>}
    </div>
  );
}

/** `keeps`: its picture stands for this PC on Home. `quiet`: the cover says what is wrong. */
function Small({ monitor, keeps, quiet, tiles, onOpen }: { monitor: Monitor; keeps: boolean; quiet: boolean; tiles: Tiles; onOpen: () => void }) {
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
  useEffect(() => { tiles.tell(monitor.id, view); }, [view]);
  useEffect(() => {
    const mine = viewer.current!;
    tiles.viewers.add(mine);
    const off = onAway((away) => mine.away(away));
    return () => { off(); mine.stop(); tiles.viewers.delete(mine); };
  }, []);
  useEffect(() => {
    if (!keeps) return undefined;
    const mine = last.current = new Keeper(link, canvas.current!, viewer.current!);
    return () => { mine.stop(); last.current = null; };
  }, [link, keeps]);
  useEffect(() => { void viewer.current!.start(); }, [state, unlocked]);
  return (
    <button type="button" className={css.small} onClick={onOpen} aria-label={`Open ${monitor.name}`} title={monitor.name}>
      <canvas ref={canvas} width={0} height={0} data-pic data-old={view.phase !== 'live' || undefined} />
      <span className={css.name} data-cut>{monitor.name}</span>
      {view.phase !== 'live' && !quiet && <span className={css.word} data-cut>{view.over ? overText(view.over, pc.name, view.text) : 'Connecting…'}</span>}
    </button>
  );
}

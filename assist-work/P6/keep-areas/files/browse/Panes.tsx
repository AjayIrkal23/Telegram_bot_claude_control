import { useCallback, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Empty, ErrorState, Loading, PcBadge, PcScope, useLink, usePc, usePcs, usePref, useSession, VpcError } from '../../../core/index.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { BOTH, PaneContext, usePane, type Pane } from '../lib/pane.ts';
import { keyOf } from '../lib/refs.ts';
import type { Ref } from '../types/files.ts';
import css from './browse.module.css';
import { Folder } from './Folder.tsx';

/** Two lists with three columns each need it. */
const ROOM = 900;

/** The folder of this PC, and where there is room the one of the other PC beside it, in the order in which the PCs always stand. */
export function Panes({ at, root }: { at: Ref; root: boolean }) {
  const pc = usePc();
  const pcs = usePcs();
  const box = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState(false);
  const wanted = usePref(BOTH, true);
  const alone = usePane();
  const other = pcs.find(({ name }) => name !== pc.name);
  const reached = useLink(other?.name) !== undefined && other !== undefined;
  const [there, setThere] = useState<Ref | null>(null);
  const [heres, setHeres] = useState<Record<string, Ref>>({});
  useLayoutEffect(() => {
    const measure = () => setRoom((box.current?.clientWidth ?? 0) >= ROOM);
    measure();
    const watch = new ResizeObserver(measure);
    if (box.current) watch.observe(box.current);
    return () => watch.disconnect();
  }, []);
  const two = room && wanted && reached;
  const show = useCallback((name: string, here: Ref) => setHeres((old) => (old[name] && keyOf(old[name]) === keyOf(here) ? old : { ...old, [name]: here })), []);
  const mine = useMemo((): Pane => ({ ...alone, show, both: room && reached ? wanted : undefined, peer: two && heres[other.name] ? { pc: other.name, dir: heres[other.name] } : undefined }),
    [alone, show, room, reached, wanted, two, heres, other]);
  // As root he goes to a page of its own, with everything that marks it.
  const theirs = useMemo((): Pane => ({ ...alone, show, both: wanted, beside: true, peer: heres[pc.name] ? { pc: pc.name, dir: heres[pc.name] } : undefined,
    enter: (name, to, asRoot) => (asRoot ? alone.enter(name, to, true) : setThere(to)) }), [alone, show, wanted, heres, pc.name]);
  const own = <div key={pc.name} className={css.pane}>{two && <Name />}<PaneContext value={mine}><Folder at={at} root={root} /></PaneContext></div>;
  const second = two && (
    <PcScope key={other.name} pc={other} className={css.pane}><Name /><PaneContext value={theirs}><Beside at={there} /></PaneContext></PcScope>
  );
  return <div ref={box} className={css.panes}>{second && pcs.indexOf(other!) < pcs.indexOf(pc) ? [second, own] : [own, second]}</div>;
}

const Name = () => <p className={css.whose}><PcBadge size={20} />{usePc().name}</p>;

/** The other half: his home folder at first. It never asks for an unlock by itself, he has not come here for it. */
function Beside({ at }: { at: Ref | null }) {
  const pc = usePc();
  const { unlocked, state } = useSession();
  const { home, error, retry } = usePlaces();
  if (state === 'offline' || state === 'unpaired') return <Empty text={state === 'offline' ? `${pc.name} does not answer.` : `${pc.name} does not know this device yet.`} />;
  if (!unlocked && state !== 'connecting') return <ErrorState error={new VpcError('locked', '')} />;
  if (!at && !home) return error ? <ErrorState error={error} onRetry={retry} /> : <Loading onRetry={retry} />;
  return <Folder at={at ?? { path: home! }} root={false} />;
}

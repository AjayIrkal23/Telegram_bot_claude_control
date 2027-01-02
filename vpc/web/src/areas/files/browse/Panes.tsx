import { useCallback, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Choice, Empty, ErrorState, Loading, PcBadge, PcScope, Section, setPref, useLink, usePc, usePcs, usePref, useSession, VpcError } from '../../../core/index.ts';
import { NoAnswer } from '../../overview/Unread.tsx';
import { usePlaces } from '../hooks/usePlaces.ts';
import { BOTH, OTHER, PaneContext, usePane, type Pane } from '../lib/pane.ts';
import { keyOf } from '../lib/refs.ts';
import type { Ref } from '../types/files.ts';
import { Edge, useSplit } from './Edge.tsx';
import { Folder } from './Folder.tsx';
import css from './panes.module.css';

/** Up to here one thing stands at a time (DESIGN-APP.md 5). */
const ROOM = 1000;

/** The folder of this PC, and where there is room the one of another PC beside it: of two, in the order in which they always stand. */
export function Panes({ at, root }: { at: Ref; root: boolean }) {
  const pc = usePc();
  const pcs = usePcs();
  const box = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState(false);
  const wanted = usePref(BOTH, true);
  const { split, edge } = useSplit();
  const alone = usePane();
  const others = pcs.filter(({ name }) => name !== pc.name);
  const used = usePref(OTHER, '');
  const other = others.find(({ name }) => name === used) ?? others[0];
  const reached = useLink(other?.name) !== undefined && other !== undefined;
  const [there, setThere] = useState<Record<string, Ref>>({});             // where each of the others stands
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
    enter: (name, to, asRoot) => (asRoot ? alone.enter(name, to, true) : setThere((old) => ({ ...old, [name]: to }))) }), [alone, show, wanted, heres, pc.name]);
  // With a switch in it the second half stays the second, whichever PC it shows.
  const first = !two || others.length > 1 || pcs.indexOf(pc) < pcs.indexOf(other);
  const wide = (left: boolean) => (two ? { flexGrow: left ? split : 1 - split } : undefined);
  const own = <div key={pc.name} className={css.pane} style={wide(first)}><PaneContext value={mine}><Folder at={at} root={root} /></PaneContext></div>;
  if (!two) return <div ref={box} className={css.panes}>{own}</div>;
  const second = (
    <PcScope key={other.name} pc={other} className={css.pane} style={wide(!first)}>
      {others.length > 1 && (
        <div className={css.which}><Section><Choice label="This half shows" value={other.name} options={others.map(({ name }) => ({ v: name, label: name }))} onChange={(name) => setPref(OTHER, name)} /></Section></div>
      )}
      <PaneContext value={theirs}><Beside at={there[other.name] ?? null} /></PaneContext>
    </PcScope>
  );
  const between = <Edge key="edge" {...edge} />;
  return <div ref={box} className={css.panes}>{first ? [own, between, second] : [second, between, own]}</div>;
}

/** The other half: his home folder at first. It never asks for an unlock by itself, he has not come here for it. */
function Beside({ at }: { at: Ref | null }) {
  const pc = usePc();
  const { unlocked, state } = useSession();
  const { home, error, retry } = usePlaces();
  const folder = at ?? (home ? { path: home } : null);
  if (unlocked && folder) return <Folder at={folder} root={false} />;
  return (
    <>
      <p className={css.whose}><PcBadge size={24} />{pc.name}</p>
      <div>
        {state === 'offline' ? <NoAnswer /> : state === 'unpaired' ? <Empty text={`${pc.name} does not know this device yet`} />
          : !unlocked && state !== 'connecting' ? <ErrorState error={new VpcError('locked', '')} /> : error ? <ErrorState error={error} onRetry={retry} /> : <Loading onRetry={retry} />}
      </div>
    </>
  );
}

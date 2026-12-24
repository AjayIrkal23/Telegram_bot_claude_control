import { useMemo, useState } from 'react';
import { Empty, Loading, usePc, useSystem, VirtualList } from '../../../core/index.ts';
import css from '../actions/actions.module.css';
import { useFolder, type Folder } from '../hooks/useFiles.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { keyOf, refOf } from '../lib/refs.ts';
import type { Item, Look, Ref } from '../types/files.ts';
import { Blocked } from './Blocked.tsx';
import browse from './browse.module.css';
import { EntryRow, Pending } from './EntryRow.tsx';
import { Places } from './Places.tsx';
import { Way } from './Way.tsx';

const LOOK: Look = { sort: 'name', desc: false, hidden: false };
const nothing = () => {};

type WalkProps = { here: Ref; folder: Folder; onGo: (to: Ref) => void };

/** Walking through the folders of a PC to choose one. `here` is the folder on view, `ready` whether it has opened; `walk` goes to `<Walk/>`. */
export function useWalk(from: Ref, root: boolean): { here: Ref; ready: boolean; walk: WalkProps } {
  const [at, setAt] = useState<Ref>(from);
  const folder = useFolder(at, root, LOOK);
  const { listing } = folder;
  const here = listing ? refOf(listing.path, listing.path_b) : at;
  return { here, ready: Boolean(listing), walk: { here, folder, onGo: setAt } };
}

export function Walk({ here, folder, onGo }: WalkProps) {
  const pc = usePc();
  const { path } = useSystem();
  const { places, home } = usePlaces();
  const { items, listing, error, need, again } = folder;
  // The PC lists folders first: everything from the first file on is of no use here.
  const folders = useMemo(() => { const end = items.findIndex((item) => item && item.type !== 'dir'); return end < 0 ? items : items.slice(0, end); }, [items]);
  return (
    <>
      {places && <Places places={places} here={here.path} onPick={onGo} />}
      <Way at={here} home={home} onGo={onGo} />
      <div className={css.dest}>
        {folders.length > 0 && (
          <VirtualList key={`${pc.name} ${keyOf(here)}`} items={folders} rowHeight={52} label={`Folders in ${path.name(here.path)}`} keyOf={(item, i) => (item ? keyOf(item.ref) : i)}
            render={(item, index) => (item ? <Target item={item} index={index} need={need} onOpen={onGo} /> : <Pending index={index} need={need} />)} />
        )}
        {listing && !folders.length && <Empty text="No folder in here." />}
        {!listing && error && <Blocked error={error} root onRoot={nothing} onUp={() => onGo({ path: path.folder(here.path) })} onRetry={() => void again()} />}
        {!listing && !error && <Loading count={4} />}
      </div>
    </>
  );
}

function Target({ item, index, need, onOpen }: { item: Item; index: number; need: (index: number) => void; onOpen: (ref: Ref) => void }) {
  return (
    <div className={browse.folder}>
      <EntryRow item={item} index={index} wide={false} chosen={false} choosing={false} need={need} onOpen={({ ref }) => onOpen(ref)} onChoose={({ ref }) => onOpen(ref)} onMenu={nothing} />
    </div>
  );
}

import { useMemo, useState } from 'react';
import { Button, Empty, Loading, Sheet, Toggle, usePc, useSystem, VirtualList } from '../../../core/index.ts';
import { Blocked } from '../browse/Blocked.tsx';
import browse from '../browse/browse.module.css';
import { EntryRow, Pending } from '../browse/EntryRow.tsx';
import { Places } from '../browse/Places.tsx';
import { Way } from '../browse/Way.tsx';
import { useFilesAct, useFolder } from '../hooks/useFiles.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { brief, countOf, keyOf, many, one, refOf } from '../lib/refs.ts';
import type { Look, Ref } from '../types/files.ts';
import type { ItemsProps } from './Dialogs.tsx';
import css from './actions.module.css';

const LOOK: Look = { sort: 'name', desc: false, hidden: false };
const nothing = () => {};

/** Where to copy or move it: he walks through the folders to the place. The PC does it as a job, which the bar of the app shows. */
export function DestSheet({ items, root, kind, from, onClose, onDone, onFail }: ItemsProps & { kind: 'copy' | 'move'; from: Ref }) {
  const pc = usePc();
  const { path } = useSystem();
  const run = useFilesAct(root);
  const { places, home } = usePlaces();
  const [at, setAt] = useState<Ref>(from);
  const [overwrite, setOverwrite] = useState(false);
  const { items: all, listing, error, need, again } = useFolder(at, root, LOOK);
  const here = listing ? refOf(listing.path, listing.path_b) : at;
  // The PC lists folders first: everything from the first file on is of no use here.
  const folders = useMemo(() => { const end = all.findIndex((item) => item && item.type !== 'dir'); return end < 0 ? all : all.slice(0, end); }, [all]);
  const word = kind === 'copy' ? 'Copy' : 'Move';
  // Into itself would never end, and to where it lies nothing has to move.
  const inside = items.some(({ ref, type }) => type === 'dir' && (here.path === ref.path || here.path.startsWith(path.join(ref.path, ''))));
  const senseless = inside || items.every(({ ref }) => path.folder(ref.path) === here.path);
  const start = async () => {
    try { onDone(await run(kind, { ...many(items.map(({ ref }) => ref)), ...one('dest', here), overwrite }, { vars: { n: countOf(items) } })); } catch (failed) { onFail(failed, items); throw failed; }
  };
  return (
    <Sheet open wide onClose={onClose} title={`${word} ${brief(countOf(items))}`} pc={pc.name} danger={root}
      actions={<Button kind="primary" disabled={!listing || senseless} onClick={start}>{`${word} to ${path.name(here.path)}`}</Button>}>
      {places && <Places places={places} here={at.path} onPick={setAt} />}
      <Way at={here} home={home} onGo={setAt} />
      <div className={css.dest}>
        {folders.length > 0 && (
          <VirtualList key={keyOf(at)} items={folders} rowHeight={52} label={`Folders in ${path.name(here.path)}`} keyOf={(item, i) => (item ? keyOf(item.ref) : i)}
            render={(item, index) => (item ? <Target item={item} index={index} need={need} onOpen={setAt} /> : <Pending index={index} need={need} />)} />
        )}
        {listing && !folders.length && <Empty text="No folder in here." />}
        {!listing && error && <Blocked error={error} root onRoot={nothing} onUp={() => setAt({ path: path.folder(at.path) })} onRetry={() => void again()} />}
        {!listing && !error && <Loading count={4} />}
      </div>
      <div className={css.switch}><span>Replace what has the same name</span><Toggle label="Replace what has the same name" checked={overwrite} onChange={setOverwrite} /></div>
    </Sheet>
  );
}

function Target({ item, index, need, onOpen }: { item: NonNullable<ReturnType<typeof useFolder>['items'][number]>; index: number; need: (index: number) => void; onOpen: (ref: Ref) => void }) {
  return (
    <div className={browse.folder}>
      <EntryRow item={item} index={index} wide={false} chosen={false} choosing={false} need={need} onOpen={({ ref }) => onOpen(ref)} onChoose={({ ref }) => onOpen(ref)} onMenu={nothing} />
    </div>
  );
}

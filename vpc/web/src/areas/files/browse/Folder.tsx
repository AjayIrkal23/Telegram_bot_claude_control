import { IconArrowDown, IconArrowUp } from '@tabler/icons-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Button, Empty, Loading, toast, usePc, useSession, useSize, useSystem, VirtualList, VpcError } from '../../../core/index.ts';
import { Dialogs } from '../actions/Dialogs.tsx';
import { useDrop } from '../hooks/useDrop.ts';
import { MOST, useFilesAct, useFolder, useLook } from '../hooks/useFiles.ts';
import { useJob } from '../hooks/useJob.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { usePane } from '../lib/pane.ts';
import { keyOf, one, refOf } from '../lib/refs.ts';
import { useSending } from '../transfers/hooks/useSending.ts';
import type { Ask, Item, Look, Ref } from '../types/files.ts';
import { Blocked } from './Blocked.tsx';
import css from './browse.module.css';
import { ChosenBar } from './ChosenBar.tsx';
import { EntryRow, Pending } from './EntryRow.tsx';
import { Find } from './Find.tsx';
import { FolderHead } from './FolderHead.tsx';
import list from './list.module.css';
import { Places } from './Places.tsx';
import { Sizes } from './Sizes.tsx';

/** `--row` of the core as a number: a finger needs more room than a mouse. */
const ROW = window.matchMedia('(pointer: fine)').matches ? 36 : 44;
const SORTS: { v: Look['sort']; label: string }[] = [{ v: 'name', label: 'Name' }, { v: 'size', label: 'Size' }, { v: 'mtime', label: 'Changed' }];

/** What lies in one folder, as himself or as root. */
export function Folder({ at, root }: { at: Ref; root: boolean }) {
  const pc = usePc();
  const system = useSystem();
  const wide = useSize() !== 'phone';
  const { actions } = useSession();
  const run = useFilesAct(root);
  const [look, setLook] = useLook();
  const { places, home } = usePlaces();
  const folder = useFolder(at, root, look);
  const { listing, items, error, need, again } = folder;
  const [chosen, setChosen] = useState<Map<string, Item>>(new Map());
  const [ask, setAsk] = useState<Ask | null>(null);
  const [view, setView] = useState<'list' | 'find' | 'sizes'>('list');
  const [job, setJob] = useState<string | null>(null);
  const here = listing ? refOf(listing.path, listing.path_b) : at;
  const key = keyOf(at);
  useEffect(() => { setChosen(new Map()); setView('list'); setAsk(null); }, [key]);
  useJob(job, () => { setJob(null); void again(); });

  const { enter: enterPane, show, beside } = usePane();
  const enter = useCallback((ref: Ref) => enterPane(pc.name, ref, root), [enterPane, pc.name, root]);
  useEffect(() => { if (listing) show?.(pc.name, here); }, [show, pc.name, keyOf(here), Boolean(listing)]);
  const choose = useCallback((item: Item) => setChosen((old) => {
    const next = new Map(old);
    if (!next.delete(keyOf(item.ref))) next.set(keyOf(item.ref), item);
    return next;
  }), []);
  const open = useCallback(async (item: Item) => {
    if (item.type === 'dir') { enter(item.ref); return; }
    // A link says where it leads, not to what: the PC opens it as a folder, or it is none.
    if (item.type === 'link' && await run('list', { ...one('path', item.ref), hidden: false, sort: 'name', desc: false, page: 0 }, { quiet: true }).then(() => true, () => false)) enter(item.ref);
    else setAsk({ kind: 'item', items: [item] });
  }, [enter, run]);
  const menu = useCallback((item: Item) => setAsk({ kind: 'item', items: [item] }), []);
  const up = () => { const parent = system.path.folder(at.path); if (listing?.parent) enter(refOf(listing.parent, listing.parent_b)); else enter({ path: parent }); };
  const asRoot = (ref: Ref, why?: string) => setAsk({ kind: 'root', ref, why });
  const changed = (made?: { job?: string }) => { setChosen(new Map()); if (made?.job) setJob(made.job); else void again(); };
  const selectAll = async () => {
    const all = await folder.all();
    if (all) setChosen(new Map(all.map((item) => [keyOf(item.ref), item])));
    else toast(`At most ${MOST} at once. Take the folder itself instead.`, 'warn');
  };

  const send = useSending(here, root, again);
  const uploads = actions.has(root ? 'rfiles.upload' : 'files.upload');
  const adds = listing && (uploads || actions.has(root ? 'rfiles.mkdir' : 'files.mkdir'));
  const drop = useDrop(uploads && listing ? (picked, into) => send(picked, items.find((item) => item && keyOf(item.ref) === into)?.ref) : null, !beside);
  const sort = (by: Look['sort']) => setLook(look.sort === by ? { desc: !look.desc } : { sort: by, desc: by !== 'name' });
  const Arrow = look.desc ? IconArrowDown : IconArrowUp;
  const taken = useMemo(() => [...chosen.values()], [chosen]);
  const isChosen = (item: Item | null | undefined) => Boolean(item) && chosen.has(keyOf(item!.ref));

  return (
    <div className={css.folder} data-wide={wide || undefined} data-over={(drop.over && !drop.over.into) || undefined} {...drop.on}>
      {/* Above the keyboard of a phone there is room for the search and what it found, not for these too. */}
      {(wide || view !== 'find') && (
        <>
          <FolderHead at={here} home={home} root={root} finding={view === 'find'} onGo={enter} onFind={() => setView(view === 'find' ? 'list' : 'find')}
            onAdd={adds ? () => setAsk({ kind: 'send' }) : null} onMore={() => setAsk({ kind: 'folder' })} />
          {/* Where he begins stand the places; from any other folder they are in its sheet. */}
          {places && !root && here.path === home && <Places places={places} here={home} onRoot={(ref) => asRoot(ref)} />}
        </>
      )}
      {view === 'find' && <Find at={here} root={root} onOpen={open} onClose={() => setView('list')} />}
      {view === 'sizes' && <Sizes at={here} root={root} onOpen={enter} onClose={() => setView('list')} />}
      {view === 'list' && (
        <>
          {wide && items.length > 0 && (
            <div className={list.columns}>
              {SORTS.map(({ v, label }) => (
                <button key={v} type="button" aria-pressed={look.sort === v} onClick={() => sort(v)}>{label}{look.sort === v && <Arrow size={14} stroke={1.6} aria-hidden="true" />}</button>
              ))}
            </div>
          )}
          <div className={css.body} data-plain={!items.length || undefined}>
            {items.length > 0 && (
              <VirtualList key={key} items={items} rowHeight={ROW} label={`Files in ${system.path.name(here.path)}`} className={chosen.size ? list.above : ''}
                keyOf={(item, i) => (item ? keyOf(item.ref) : i)}
                render={(item, index) => (item
                  ? <EntryRow item={item} index={index} wide={wide} chosen={isChosen(item)} choosing={chosen.size > 0} need={need} onOpen={open} onChoose={choose}
                      above={isChosen(items[index - 1])} below={isChosen(items[index + 1])} aimed={drop.over !== null && drop.over.into === keyOf(item.ref)} onMenu={menu} />
                  : <Pending index={index} need={need} />)} />
            )}
            {listing && !items.length && <Empty text="This folder is empty." />}
            {!listing && error && <Blocked error={error} root={root} onRoot={() => asRoot(at)} onUp={up} onRetry={() => void again()} />}
            {!listing && !error && <Loading count={8} onRetry={() => void again()} />}
          </div>
          {listing && error && <div className={css.strip} role="alert"><p>{error.msg || `${pc.name} did not answer.`}</p><Button kind="plain" onClick={again}>Try again</Button></div>}
        </>
      )}
      {taken.length > 0 && <ChosenBar items={taken} root={root} onAsk={setAsk} onAll={selectAll} onNone={() => setChosen(new Map())} onDone={changed} onFail={(failed) => fail(failed, taken)} />}
      {ask && (
        <Dialogs ask={ask} at={here} root={root} look={look} onLook={setLook} onAsk={setAsk} onClose={() => setAsk(null)} onDone={changed} onFail={fail}
          onSizes={() => setView('sizes')} onAll={selectAll} onEnter={enter} onPicked={(picked) => send(picked)} />
      )}
    </div>
  );

  /** What an action could not do, where the page knows a way on. The sentence itself has been shown already. */
  function fail(failed: unknown, of: Item[]): void {
    const reason = failed instanceof VpcError ? failed.extra.reason : null;
    if (reason === 'no_trash' && actions.has('files.delete')) setAsk({ kind: 'delete', items: of });
    else if (reason === 'permission' && !root && actions.has('rfiles.list')) asRoot(here, failed instanceof VpcError ? failed.msg : undefined);
    void again();
  }
}

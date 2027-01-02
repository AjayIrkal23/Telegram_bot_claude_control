import { IconArrowDown, IconArrowUp } from '@tabler/icons-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Button, Empty, ErrorState, toast, usePc, useSession, useSize, useSystem, VirtualList, VpcError } from '../../../core/index.ts';
import { overlays } from '../../../core/state/overlays.ts';
import { Unread } from '../../overview/Unread.tsx';
import { Dialogs } from '../actions/Dialogs.tsx';
import { useDrop } from '../hooks/useDrop.ts';
import { MOST, useFilesAct, useFolder, useLook } from '../hooks/useFiles.ts';
import { useJob } from '../hooks/useJob.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { useAway, useShut } from '../hooks/useShut.ts';
import { useSpot } from '../hooks/useSpot.ts';
import { usePane } from '../lib/pane.ts';
import { keyOf, one, refOf, wayTo } from '../lib/refs.ts';
import { useSending } from '../transfers/hooks/useSending.ts';
import { placeName } from '../transfers/lib/words.ts';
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
import { Trouble } from './Trouble.tsx';

/** `--row` of the core as a number: a finger needs more room than a mouse. */
const ROW = window.matchMedia('(pointer: fine)').matches ? 36 : 44;
const SORTS: { v: Look['sort']; label: string }[] = [{ v: 'name', label: 'Name' }, { v: 'size', label: 'Size' }, { v: 'mtime', label: 'Changed' }];
/** What the other half is told while no folder is on view here. It still knows this PC: without that, "Move to…" would come and go there. */
const NOWHERE: Ref = { path: '' };

/** Draws nothing: several copies may run at once, and each changes the folder when it ends. */
function After({ id, onEnd }: { id: string; onEnd: () => void }) {
  useJob(id, onEnd);
  return null;
}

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
  const [marked, setMarked] = useState<Map<string, Item>>(new Map());
  // Only what he can see: "Trash" must not take a file that is hidden again, and one that somebody else took away is not there to be counted.
  const chosen = useMemo(() => {
    const there = listing && items.every(Boolean) ? new Set(items.map((item) => keyOf(item!.ref))) : null;
    return new Map([...marked].filter(([id, { name, kept }]) => (look.hidden || kept || !name.startsWith('.')) && (!there || there.has(id))));
  }, [marked, listing, items, look.hidden]);
  const [ask, setAsk] = useState<Ask | null>(null);
  const [view, setView] = useState<'list' | 'find' | 'sizes'>('list');
  const [jobs, setJobs] = useState<string[]>([]);      // copies and moves that he began here and that still run
  const [turn, setTurn] = useState(0);                 // goes up with every change that was made here
  const shut = useShut();
  const away = useAway();
  const here = listing ? refOf(listing.path, listing.path_b) : at;
  const key = keyOf(at);
  const spot = useSpot(`${pc.name} ${root} ${look.sort} ${look.desc} ${look.hidden} ${keyOf(here)}`,!shut && view === 'list' && items.length > 0);
  const onView = useRef('');                           // empty when he has left: an answer that comes later does nothing any more
  useEffect(() => {
    onView.current = key;
    setMarked(new Map());
    setView('list');
    setAsk(null);
    return () => { onView.current = ''; };
  }, [key]);
  const reread = () => { setTurn((n) => n + 1); void again(); };

  const { enter: enterPane, show, beside } = usePane();
  const enter = useCallback((ref: Ref) => enterPane(pc.name, ref, root), [enterPane, pc.name, root]);
  // Also when it leaves the page: a half that has locked or stopped answering draws no folder any more.
  useEffect(() => { show?.(pc.name, listing ? here : NOWHERE); return () => show?.(pc.name, NOWHERE); }, [show, pc.name, keyOf(here), Boolean(listing)]);
  const choose = useCallback((item: Item) => setMarked((old) => {
    const next = new Map(old);
    if (!next.delete(keyOf(item.ref))) next.set(keyOf(item.ref), item);
    return next;
  }), []);
  const open = useCallback(async (item: Item) => {
    if (item.type === 'dir') { enter(item.ref); return; }
    // A link says where it leads, not to what: the PC opens it as a folder, or it is none.
    const from = onView.current;
    const leads = item.type === 'link' && await run('list', { ...one('path', item.ref), hidden: false, sort: 'name', desc: false, page: 0 }, { quiet: true }).then(() => true, () => false);
    if (from !== onView.current) return;                 // he has gone elsewhere while the PC looked
    if (leads) enter(item.ref); else setAsk({ kind: 'item', items: [item] });
  }, [enter, run]);
  const menu = useCallback((item: Item) => setAsk({ kind: 'item', items: [item] }), []);
  const above = wayTo(at, system.path).at(-2)?.ref;         // none above the disk itself
  const asRoot = (ref: Ref, why?: string) => setAsk({ kind: 'root', ref, why });
  const changed = (made?: { job?: string }) => { setMarked(new Map()); if (made?.job) setJobs((old) => [...old, made.job!]); else reread(); };
  const selectAll = async () => {
    const from = onView.current;
    try {
      const all = await folder.all();
      if (from !== onView.current) return;
      if (all) setMarked(new Map(all.map((item) => [keyOf(item.ref), item])));
      else toast(`At most ${MOST} at once. Take the folder itself instead.`, 'warn');
    } catch (failed) { toast((failed as VpcError).msg, 'warn', pc.name); }         // a query says nothing by itself
  };

  const send = useSending(here, root, again);
  const uploads = actions.has(root ? 'rfiles.upload' : 'files.upload');
  const adds = !away && listing && (uploads || actions.has(root ? 'rfiles.mkdir' : 'files.mkdir'));
  const drop = useDrop(!away && uploads && listing ? (picked, into) => send(picked, items.find((item) => item && keyOf(item.ref) === into)?.ref) : null, !beside);
  const sort = (by: Look['sort']) => setLook(look.sort === by ? { desc: !look.desc } : { sort: by, desc: by !== 'name' });
  const Arrow = look.desc ? IconArrowDown : IconArrowUp;
  const taken = useMemo(() => [...chosen.values()], [chosen]);
  const isChosen = (item: Item | null | undefined) => Boolean(item) && chosen.has(keyOf(item!.ref));

  return (
    <div className={css.folder} data-wide={wide || undefined} data-over={(drop.over && !drop.over.into) || undefined} {...drop.on}>
      <FolderHead at={here} home={home} root={root} finding={view === 'find'} onGo={enter} onFind={shut ? null : () => setView(view === 'find' ? 'list' : 'find')}
        onAdd={adds ? () => setAsk({ kind: 'send' }) : null} onMore={shut ? null : () => setAsk({ kind: 'folder' })} />
      {/* Where he begins stand the places; from any other folder they are in its sheet. Above the keyboard of a phone there is room for the search and what it found, not for these too. */}
      {places && !root && here.path === home && (wide || shut || view !== 'find') && <Places places={places} here={home} onRoot={(ref) => asRoot(ref)} />}
      {shut && <div className={css.body} data-plain><ErrorState error={new VpcError('locked', '')} /></div>}
      {!shut && view === 'find' && <Find at={here} root={root} turn={turn} onOpen={open} onClose={() => setView('list')} />}
      {!shut && view === 'sizes' && <Sizes at={here} root={root} onOpen={enter} onClose={() => setView('list')} />}
      {!shut && view === 'list' && (
        <>
          {wide && items.length > 0 && (
            <div className={list.columns}>
              {SORTS.map(({ v, label }) => (
                <button key={v} type="button" aria-pressed={look.sort === v} onClick={() => sort(v)}>{label}{look.sort === v && <Arrow size={14} stroke={1.6} aria-hidden="true" />}</button>
              ))}
            </div>
          )}
          <div {...spot} className={css.body} data-plain={!items.length || undefined} data-away={(away && Boolean(listing)) || undefined}>
            {items.length > 0 && (
              <VirtualList key={key} items={items} rowHeight={ROW} label={`Files in ${placeName(pc.name, here.path)}`} className={chosen.size ? list.above : ''}
                keyOf={(item, i) => (item ? keyOf(item.ref) : i)}
                render={(item, index) => (item
                  ? <EntryRow item={item} index={index} wide={wide} chosen={isChosen(item)} choosing={chosen.size > 0} need={need} onOpen={open} onChoose={choose}
                      above={isChosen(items[index - 1])} below={isChosen(items[index + 1])} aimed={drop.over !== null && drop.over.into === keyOf(item.ref)} onMenu={menu} />
                  : <Pending index={index} need={need} />)} />
            )}
            {listing && !items.length && (
              <Empty text="This folder is empty." note={look.hidden ? undefined : 'Hidden files are not shown.'}
                action={adds && <Button onClick={() => setAsk({ kind: 'send' })}>Add files</Button>} />
            )}
            {!listing && error && <Blocked error={error} root={root} onRoot={() => asRoot(at)} onUp={above && (() => enter(above))} onRetry={() => void again()} />}
            {!listing && !error && <Unread error={null} again={() => void again()} count={8} />}
          </div>
          {listing && <Trouble away={away} error={error} onRetry={again} />}
        </>
      )}
      {!shut && !away && taken.length > 0 && <ChosenBar items={taken} root={root} onAsk={setAsk} onAll={selectAll} onNone={() => setMarked(new Map())} onDone={changed} onFail={(failed) => fail(failed, taken)} />}
      {/* A lock takes what they show of the disk away, and the unlock brings them back. Only the one that waits for files of this device stays: he may be choosing them now. */}
      {ask && (!shut || ask.kind === 'send') && (
        <Dialogs ask={ask} at={here} root={root} look={look} onLook={setLook} onAsk={setAsk} onClose={() => setAsk(null)} onDone={changed} onFail={fail}
          onSizes={() => setView('sizes')} onAll={items.length ? selectAll : null} onEnter={enter} onPicked={(picked) => send(picked)} />
      )}
      {jobs.map((id) => <After key={id} id={id} onEnd={() => { setJobs((old) => old.filter((one_) => one_ !== id)); reread(); }} />)}
    </div>
  );

  /** What an action could not do, where the page knows a way on. The core has just opened a sheet with the reason: the way on comes when he has read it, not on top of it. */
  function fail(failed: unknown, of: Item[]): void {
    const reason = failed instanceof VpcError ? failed.extra.reason : null;
    const from = onView.current;
    const then = (next: () => void) => void Promise.all(overlays.get().map(({ answer }) => answer)).then(() => { if (from === onView.current) next(); });
    if (reason === 'no_trash' && actions.has('files.delete')) then(() => setAsk({ kind: 'delete', items: of }));
    else if (reason === 'permission' && !root && actions.has('rfiles.list')) then(() => asRoot(here, (failed as VpcError).msg));
    void again();
  }
}

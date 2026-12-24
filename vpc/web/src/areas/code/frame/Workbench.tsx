import { findNext, findPrevious, openSearchPanel } from '@codemirror/search';
import { IconFolderCode } from '@tabler/icons-react';
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { Button, Empty, isPhone, KeyRow, Loading, Segmented, Sheet, useBackButton, usePc, useSession, useSystem } from '../../../core/index.ts';
import { useRoom } from '../../terminal/hooks/useRoom.ts';
import { Diff } from '../diff/Diff.tsx';
import { KEYS, pressKey } from '../editor/commands.ts';
import { Pane } from '../editor/Pane.tsx';
import { useNoZoom } from '../editor/pinch.ts';
import { useCommitted, useGit } from '../hooks/useDesk.ts';
import { usePageKeys, useRoomOf, useTyping, type PageKey } from '../hooks/usePage.ts';
import { PART, TREE } from '../lib/kept.ts';
import { EntrySheet, NameSheet } from '../project/EntrySheet.tsx';
import { FindFile } from '../project/FindFile.tsx';
import project_ from '../project/project.module.css';
import { Side } from '../project/Side.tsx';
import { useTerminals } from '../terminal/useTerminals.ts';
import type { Place } from '../types/code.ts';
import type { Compared, Over, SideView, Work } from '../types/page.ts';
import type { Desk } from '../work/desk.ts';
import { save } from '../work/versions.ts';
import { Edge } from './Edge.tsx';
import css from './frame.module.css';
import { PhoneHead, WideHead } from './Head.tsx';
import { CloseSheet, KeysSheet, LineSheet, MoreSheet } from './Sheets.tsx';
import { Start } from './Start.tsx';
import { Status } from './Status.tsx';
import { Tabs } from './Tabs.tsx';
import { useDropBeside } from './useDropBeside.ts';

/** xterm.js is larger than the editor, and comes when he wants a terminal. */
const Beside = lazy(() => import('../terminal/Beside.tsx').then((part) => ({ default: part.Beside })));

/**
 * Tree, texts and terminal of one project. Everything keeps its place in the tree of the page at each width: a tablet that is turned keeps its cursor, its terminal and
 * the sheet that is open.
 */
export function Workbench({ desk }: { desk: Desk }) {
  const pc = usePc();
  const { actions } = useSession();
  const { terminal } = useSystem();
  const box = useRef<HTMLDivElement>(null);
  const room = useRoomOf(box);
  const { kept, active, second, current } = desk;
  const { project } = kept;
  const git = useGit(project?.root, Boolean(project?.git));
  const [over, ask] = useState<Over | null>(null);
  const [view, setView] = useState<SideView>('files');
  const [diff, setDiff] = useState<Compared | null>(null);
  const [front, setFront] = useState<'code' | 'terminal'>('code');
  const [typing, setTyping] = useTyping();
  const [inShell, setInShell] = useState(false);
  const { low } = useRoom(isPhone, Boolean(typing), () => (document.activeElement as HTMLElement | null)?.blur());
  useNoZoom();
  useBackButton(diff ? () => setDiff(null) : null);
  useEffect(() => () => desk.write(), [desk]);                       // where the cursor stands, for the next opening
  const phone = room === 'phone';
  const hasTerminal = actions.has('term.new') && Boolean(project);
  const shown = hasTerminal && (phone ? front === 'terminal' : kept.terminal);
  const [met, setMet] = useState(false);
  useEffect(() => { if (shown) setMet(true); }, [shown]);
  const terminals = useTerminals(project, met || shown);
  useCommitted(active, git);
  useCommitted(second, git);
  useEffect(() => { if (diff && active && active.path !== diff.path) setDiff(null); }, [active?.key]);

  const toText = () => { setFront('code'); setInShell(false); requestAnimationFrame(() => { if (!isPhone) desk.current?.view?.focus(); }); };
  const open = (path: string, place?: Place) => { setDiff(null); toText(); void desk.arrive(path, { place, folder: false }); };
  const showTerminal = (on: boolean) => {
    if (phone) setFront(on ? 'terminal' : 'code'); else desk.set({ terminal: on });
    setInShell(on);
    if (!on) toText();
  };
  const work: Work = useMemo(() => ({
    desk, git, project, room, touch: isPhone, ask, open, view, setView, diff, setDiff: (next) => { setDiff(next); if (next) setFront('code'); },
    terminalIn: hasTerminal ? (folder) => { showTerminal(true); void terminals.make(folder).catch(() => {}); } : null,
  }), [desk, desk.bell.get(), git, project, room, view, diff, hasTerminal, terminals, phone]);

  const find = () => { if (current?.view) { setFront('code'); openSearchPanel(current.view); } };
  const saveNow = () => (current ? save(desk, current) : undefined);
  const side = (what: SideView) => { setView(what); if (room !== 'wide') ask({ kind: 'side' }); else if (!kept.side) desk.set({ side: true }); };
  const keys: Record<PageKey, () => void> = {
    save: () => void saveNow(), find, search: () => side('search'), names: () => { if (project) ask({ kind: 'names' }); }, line: () => { if (current?.view) ask({ kind: 'line' }); },
    terminal: () => { if (hasTerminal) showTerminal(!shown); }, next: () => { if (current?.view) findNext(current.view); }, previous: () => { if (current?.view) findPrevious(current.view); },
  };
  usePageKeys((key) => keys[key]());
  const { half, handlers } = useDropBeside(desk, room !== 'phone');

  const covers = isPhone && (Boolean(typing) || low) && front === 'code';
  const head = { work, onSave: saveNow, onFind: find };
  const close = () => ask(null);
  const texts = diff ? <Diff key={`${diff.path} ${diff.base}`} work={work} compared={diff} columns={room === 'wide' && !shown || room === 'wide' && kept.way === 'below'} onClose={() => setDiff(null)} />
    : active ? [active, ...(second && !phone ? [second] : [])].map((file) => (
      <Pane key={file === second ? 'second' : 'first'} desk={desk} file={file} focused={!inShell && file === current} ask={ask} onTyping={setTyping} />
    )) : project ? (
      <Empty icon={IconFolderCode} text={`No file of ${project.name} is open.`} action={<><Button kind="primary" onClick={() => ask({ kind: 'names' })}>Find file</Button>{room !== 'wide' && <Button onClick={() => side('files')}>Show the files</Button>}</>} />
    ) : <Start desk={desk} onOpen={(folder) => desk.arrive(folder)} />;
  return (
    <div ref={box} className={css.page} data-room={room} data-covers={covers || undefined} data-low={low || undefined}>
      <div className={css.body}>
        {room === 'wide' && kept.side && project && <aside className={css.aside} style={{ width: `${kept.tree}rem` }}><Side work={work} project={project} onOpened={() => {}} /></aside>}
        {room === 'wide' && kept.side && project && <Edge label="Width of the files" along="x" unit="rem" size={kept.tree} {...TREE} step={1} onSize={(tree) => desk.set({ tree })} />}
        <div className={css.work} data-way={shown && !phone ? kept.way : undefined}>
          <div className={css.texts} hidden={phone && front === 'terminal'} {...handlers} onFocusCapture={() => setInShell(false)}>
            {/* A button up here does not take the cursor out of the text: he goes on typing after Save, and the keyboard of a phone stays. A tab has to, or it could not be drawn. */}
            <div className={css.top} onMouseDown={(event) => { if (typing && !(event.target as Element).closest('[role="tab"]')) event.preventDefault(); }}>
              {phone ? <PhoneHead {...head} /> : <WideHead {...head} terminal={shown} onTerminal={hasTerminal ? () => showTerminal(!shown) : null} onSide={() => (room === 'wide' ? desk.set({ side: !kept.side }) : ask({ kind: 'side' }))} />}
            </div>
            <div className={css.panes} data-half={half || undefined}>{desk.arriving && !active ? <Loading shape="block" /> : texts}</div>
            {!phone && !low && <Status desk={desk} git={git} onAbout={() => ask({ kind: 'more' })} />}
          </div>
          {shown && !phone && <Edge label={`Size of the ${terminal}`} along={kept.way === 'beside' ? 'x' : 'y'} unit="part" from="end" size={kept.part} {...PART} step={0.05} onSize={(part) => desk.set({ part })} />}
          {(met || shown) && project && (
            <div className={css.terminal} hidden={!shown} style={phone ? undefined : { flexBasis: `${kept.part * 100}%` }} onFocusCapture={() => setInShell(true)}>
              <Suspense fallback={<Loading shape="block" />}>
                <Beside pc={pc.name} project={project} terminals={terminals} shown={shown} focused={inShell} way={phone ? null : kept.way}
                  onWay={() => desk.set({ way: kept.way === 'below' ? 'beside' : 'below' })} onClose={() => showTerminal(false)} onPath={(path, place) => { toText(); setDiff(null); void desk.arrive(path, { place }).catch(() => {}); }} />
              </Suspense>
            </div>
          )}
        </div>
      </div>
      {phone && !covers && project && (
        <div className={css.foot}>
          <Button icon={IconFolderCode} onClick={() => side('files')}>Files</Button>
          {hasTerminal && <Segmented label="What stands here" value={front} options={[{ v: 'code', label: 'Code' }, { v: 'terminal', label: terminal }]} onChange={(next) => showTerminal(next === 'terminal')} />}
        </div>
      )}
      {isPhone && typing === 'text' && front === 'code' && current?.view && !current.view.state.readOnly && <KeyRow keys={KEYS} label="Signs" onKey={(id) => { if (current.view) pressKey(current.view, id); }} />}
      <Sheet open={over?.kind === 'side'} onClose={close} title="Project">
        {project ? <div className={project_.inSheet}><Tabs desk={desk} ask={ask} onShown={close} /><Side work={work} project={project} onOpened={close} /></div> : <Start desk={desk} onOpen={(folder) => { void desk.arrive(folder); }} />}
      </Sheet>
      <Sheet open={over?.kind === 'projects'} onClose={close} title="Open a project"><Start desk={desk} onOpen={(folder) => { close(); setView('files'); return desk.arrive(folder); }} /></Sheet>
      {over?.kind === 'names' && project && <FindFile desk={desk} project={project} onOpen={open} onClose={close} />}
      {over?.kind === 'line' && current && <LineSheet file={current} onClose={close} />}
      {over?.kind === 'more' && <MoreSheet work={work} onClose={close} />}
      {over?.kind === 'help' && <KeysSheet onClose={close} />}
      {over?.kind === 'close' && <CloseSheet desk={desk} file={over.file} onClose={close} />}
      {over?.kind === 'entry' && <EntrySheet work={work} entry={over.entry} onClose={close} />}
      {over?.kind === 'name' && <NameSheet work={work} over={over} onClose={close} />}
    </div>
  );
}

import { IconLayoutColumns, IconLayoutRows, IconLayoutSidebar, IconPlus } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Button, Empty, go, Screen, useBackButton, usePc, useSession, useSystem, useTopic } from '../../../core/index.ts';
import { Unread } from '../../overview/Unread.tsx';
import { useAsked } from '../../overview/useAsked.ts';
import type { OwnKey } from '../input/own.ts';
import { hasEditor } from '../lib/kept.ts';
import { forget, rootOf, withMade } from '../lib/made.ts';
import { noun } from '../lib/words.ts';
import { isBusy, List } from '../list/List.tsx';
import { NewSheet } from '../list/NewSheet.tsx';
import { TerminalPane } from '../pane.tsx';
import type { ClaudeRow, TermRow } from '../types/term.ts';
import { Chooser } from './Chooser.tsx';
import css from './desk.module.css';
import { bring, front, keepDesk, neighbour, readDesk, type Desk as Kept } from './desk.ts';
import { Edge } from './Edge.tsx';
import { Tabs, type Tab } from './Tabs.tsx';

/**
 * The terminals of a PC. On a computer a tab for each, two of them at once when he wants, the list only when he asks for it; in a narrower window the list or
 * one of them. Every pane and every sheet has one place in the tree at each width, or turning a tablet would close it and lose what he typed.
 * `asked`: the terminal that the path names.
 */
export function Desk({ asked, wide }: { asked?: string; wide: boolean }) {
  const pc = usePc();
  const words = useSystem();
  const { unlocked, state: session } = useSession();                  // behind the lock no tab names a terminal (security.md 6)
  // On a computer each half says that it is locked, and offers the Unlock; the list beside them says nothing.
  const shut = !unlocked && (session === 'ready' || session === 'locked');
  const { data, error, stale, again: ask } = useAsked<{ rows: TermRow[] }>('terms');
  const [desk, setDesk] = useState<Kept>(() => { if (asked) bring(pc.name, asked); return readDesk(pc.name); });
  /** Only for a narrow window: a terminal is on view, not the list. */
  const [open, setOpen] = useState(Boolean(asked));
  const [making, setMaking] = useState<'me' | 'root' | null>(null);
  const [printed, setPrinted] = useState<ReadonlySet<string>>(new Set());
  const [met, setMet] = useState<ReadonlySet<string>>(new Set());
  const [inFront, setInFront] = useState<'first' | 'other'>('first');
  const [again, setAgain] = useState(0);                              // he chose the one that is in front: it takes the keyboard
  const change = (patch: Partial<Kept>) => setDesk((old) => { const next = { ...old, ...patch }; keepDesk(pc.name, next); return next; });
  const listed = data?.rows ?? null;
  const rows = listed && withMade(listed, desk.active);

  // A session of Claude that he came with stays as a tab until he closes it or it is over.
  const { data: claude } = useTopic<{ rows: ClaudeRow[] }>('claude', {}, { pause: !desk.extra.length });
  const extra = desk.extra.filter((id) => !claude || claude.rows.some(({ key }) => `c${key}` === id));
  // In a narrow window he sees the one that he chose, also when it is over: the pane says so, and nothing takes its place.
  const active = wide ? rows && front(rows, extra, desk.active) : open ? desk.active : null;
  useEffect(() => {
    if (!active) return;
    setMet((old) => (old.has(active) ? old : new Set(old).add(active)));
    setPrinted((old) => { if (!old.has(active)) return old; const next = new Set(old); next.delete(active); return next; });
  }, [active]);
  // The window became narrow: he stays at the terminal that he had in front.
  useEffect(() => { if (wide && active) setOpen(true); }, [wide, active]);
  const toList = () => { if (asked) go([pc.name, 'terminal']); else setOpen(false); };
  useBackButton(!wide && open && !asked ? toList : null);

  const choose = (id: string) => { if (id === active) setAgain((n) => n + 1); setInFront('first'); change({ active: id }); };
  const show = (id: string) => (wide ? choose(id) : go([pc.name, 'terminal', id]));
  const tabs: Tab[] = [
    ...(rows ?? []).map((row) => ({ id: row.id, title: row.title, root: row.root, busy: isBusy(row), dead: row.dead, printed: printed.has(row.id) })),
    ...extra.map((id) => ({
      id, title: claude?.rows.find(({ key }) => `c${key}` === id)?.label ?? 'Claude', root: false, busy: true, dead: false, printed: printed.has(id),
    })),
  ];
  const { split } = desk;
  const gone = (id: string) => {
    const next = neighbour(tabs.map((tab) => tab.id), id, -1);
    forget(id);
    change({ extra: desk.extra.filter((one) => one !== id), ...(id === active ? { active: next === id ? null : next } : {}) });
    if (!wide) toList();
  };
  const divide = () => {
    if (split) { change({ split: null }); setInFront('first'); return; }
    const beside = tabs.length === 2 ? tabs.find(({ id }) => id !== active)!.id : null;
    change({ split: { way: 'beside', part: 0.5, other: beside ? { pc: pc.name, id: beside } : null } });
  };
  const own = (key: OwnKey) => {
    if (key === 'next' || key === 'previous') { const id = neighbour(tabs.map((tab) => tab.id), active, key === 'next' ? 1 : -1); if (id) show(id); }
    else if (key === 'split') { if (wide) divide(); }
    else if (key === 'editor' && hasEditor()) { const folder = rows?.find(({ id }) => id === active)?.folder; if (folder) go([pc.name, 'files', 'code', folder]); }
  };
  // The one beside is not drawn twice: two views of one terminal would take each other's size.
  const beside = split?.other?.pc === pc.name && split.other.id === active ? null : split?.other ?? null;
  // It goes out of sight in a narrow window and comes back with it; there it is not connected before he has seen it.
  const [seen, setSeen] = useState(false);
  useEffect(() => { if (wide && split) setSeen(true); }, [wide, Boolean(split)]);
  const panes = active ? [...new Set([...tabs.map(({ id }) => id), active])].filter((id) => id === active || (wide && met.has(id) && !(beside?.pc === pc.name && beside.id === id))) : [];
  const list = <List rows={rows} error={error} again={ask} stale={stale} chosen={wide ? active ?? undefined : undefined} slim={wide} onOpen={show} onNew={setMaking} />;
  return (
    <div className={css.desk}>
      {wide && rows && (
        <div className={css.top}>
          <Button kind="plain" icon={IconLayoutSidebar} label="List of all terminals" pressed={desk.list} onClick={() => change({ list: !desk.list })} />
          <Tabs tabs={unlocked ? tabs : []} active={active} onChoose={choose} />
          <Button kind="plain" icon={IconPlus} label={`New ${noun(words)}`} disabled={session !== 'ready'} onClick={() => setMaking('me')} />
          <span className={css.grow} />
          {split && <Button kind="plain" icon={split.way === 'beside' ? IconLayoutRows : IconLayoutColumns} label={split.way === 'beside' ? 'One above the other' : 'Side by side'}
            onClick={() => change({ split: { ...split, way: split.way === 'beside' ? 'below' : 'beside' } })} />}
          {tabs.length > 0 && <Button kind="plain" icon={split?.way === 'below' ? IconLayoutRows : IconLayoutColumns} label="Split" pressed={Boolean(split)} onClick={divide} />}
        </div>
      )}
      <div className={css.middle}>
        {wide ? desk.list && !shut && <div className={css.side}>{list}</div> : !active && <div className={css.only}><Screen>{list}</Screen></div>}
        <div className={css.panes} data-way={wide ? split?.way : undefined} hidden={!wide && !active}>
          <div className={css.first} style={wide && split ? { flexBasis: `${split.part * 100}%` } : undefined}>
            {panes.map((id) => (
              <TerminalPane key={id} pc={pc.name} id={id} root={rootOf(id, listed) ?? undefined} hidden={id !== active} focused={wide && inFront === 'first'} take={again} onFocus={() => setInFront('first')} onOwnKey={own}
                onBack={wide ? undefined : toList} onGone={() => gone(id)} onPrinted={() => setPrinted((old) => (old.has(id) ? old : new Set(old).add(id)))} />
            ))}
            {wide && !active && (rows && unlocked ? (
              <Empty text={`No ${noun(words)} open on ${pc.name}.`} action={<Button kind="primary" disabled={session !== 'ready'} onClick={() => setMaking('me')}>New {noun(words)}</Button>} />
            ) : <Unread error={error} again={ask} shape="block" />)}
          </div>
          {wide && split && <Edge way={split.way} part={split.part} onMove={(part) => change({ split: { ...split, part } })} />}
          {split && (wide || seen) && (
            <div className={css.other} hidden={!wide}>
              {beside ? (
                <TerminalPane key={`${beside.pc} ${beside.id}`} pc={beside.pc} id={beside.id} hidden={!wide} named={beside.pc !== pc.name} focused={wide && inFront === 'other'} onFocus={() => setInFront('other')} onOwnKey={own}
                  onBack={() => change({ split: { ...split, other: null } })} onGone={() => change({ split: { ...split, other: null } })} />
              ) : <Chooser pc={pc.name} not={active} locked={shut} onChoose={(other) => { change({ split: { ...split, other } }); setInFront('other'); }} onClose={divide} />}
            </div>
          )}
        </div>
      </div>
      {making && <NewSheet root={making === 'root'} onClose={() => setMaking(null)} onDone={(id) => { setMaking(null); show(id); }} />}
    </div>
  );
}

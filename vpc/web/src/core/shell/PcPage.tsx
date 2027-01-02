import { useCallback, useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import { absent } from '../act/texts.ts';
import { requestUnlock } from '../act/unlock.tsx';
import { Button } from '../kit/Button.tsx';
import { PcScope } from '../kit/PcBadge.tsx';
import { Screen } from '../kit/Screen.tsx';
import { Empty } from '../kit/States.tsx';
import { Activity } from '../pages/Activity.tsx';
import { PcsPage } from '../pages/pcs/PcsPage.tsx';
import { AwayPage } from '../pages/AwayPage.tsx';
import { Paired } from '../pages/Paired.tsx';
import { SettingsList } from '../pages/SettingsList.tsx';
import { ThisApp } from '../pages/ThisApp.tsx';
import { findLink, getAreas } from '../state/app.ts';
import { NeedUnlockContext, useActivity, useLinkState, usePc, useSession } from '../state/hooks.ts';
import { go, replace, usePath } from '../state/nav.ts';
import { useSize } from '../state/size.ts';
import { DESKTOP_PAGES, serves } from '../system.ts';
import type { AreaDef } from '../types/area.ts';
import type { Pc } from '../types/pc.ts';
import { Boundary } from './Boundary.tsx';
import { PcHeader } from './PcHeader.tsx';
import css from './shell.module.css';

/** One PC with everything of it. `path` begins with the tab. */
export function PcPage({ pc, path }: { pc: Pc; path: string[] }) {
  const page = path[0] === 'settings' ? path[0] : path.slice(0, 2).join('/');          // Settings makes only its page anew, not the list beside it
  return (
    <PcScope pc={pc} className={css.pc}>
      {useSize() === 'phone' && <PcHeader pc={pc} path={path} />}
      <AskForUnlock pc={pc} page={path.join('/')}>
        <div className={css.body}><Boundary key={page}><Page pc={pc} path={path} /></Boundary></div>
      </AskForUnlock>
    </PcScope>
  );
}

/** A page that needs the unlock opens its sheet by itself, once: after "no" the page has its own button. */
function AskForUnlock({ pc, page, children }: { pc: Pc; page: string; children: ReactNode }) {
  const asked = useRef('');
  const { unlocked } = useSession(pc.name);
  useActivity();
  useEffect(() => { if (unlocked) asked.current = ''; }, [unlocked]);
  const need = useCallback(() => {
    const link = findLink(pc.name);
    if (!link || asked.current === page) return;
    asked.current = page;
    void requestUnlock(link);
  }, [pc.name, page]);
  return <NeedUnlockContext value={need}>{children}</NeedUnlockContext>;
}

function Page({ pc, path }: { pc: Pc; path: string[] }) {
  const state = useLinkState();
  const [tab, id, ...rest] = path;
  if (tab === 'settings') return <Settings pc={pc} id={id} rest={rest} />;
  const link = findLink(pc.name);
  if (tab === 'overview' && !id && link && state.state === 'offline') return <Detail><AwayPage link={link} /></Detail>;
  const inside = getAreas().find((one) => one.tab === tab && one.id === id && id !== tab);        // a page of its own inside the tab: the editor
  const area = getAreas().find((one) => one.tab === tab && one.id === tab) ?? getAreas().find((one) => one.tab === tab);
  if (!area || !serves(state, tab)) return <Detail><Missing page={tab} /></Detail>;
  if (inside) return <Detail><AreaPage pc={pc} area={inside} rest={rest} /></Detail>;
  return <Detail><area.Page rest={path.slice(1)} /></Detail>;
}

/** The list or a page, from 600 px both. The page keeps its place in the tree at every size: a new one would lose its open sheet and what he typed. */
function Settings({ pc, id, rest }: { pc: Pc; id?: string; rest: string[] }) {
  const state = useLinkState();
  const both = useSize() !== 'phone';
  const used = useRef(false);
  // Beside the list there is always a page: without a choice the first one that this PC has. What he used of it he has chosen: it stays in a narrower window.
  const first = getAreas().find((area) => area.tab === 'settings' && serves(state, area.id) && !absent(area.needs, state.caps, pc))?.id ?? 'paired';
  const shown = id ?? (both || used.current ? first : undefined);
  useEffect(() => {
    if (id) used.current = false;
    else if (!both && shown) replace([pc.name, 'settings', shown]);
  }, [pc.name, id, both, shown]);
  const use = () => { used.current = !id; };
  // The list stays where he scrolled it: kit/Screen keeps a place for each path, and every page that he chooses is another one.
  const list = useRef<HTMLDivElement>(null);
  const kept = useRef<number>(undefined);
  const place = usePath().join('/');
  useLayoutEffect(() => {
    const box = list.current?.firstElementChild?.firstElementChild;          // the scrolling part of that Screen
    if (box && kept.current !== undefined) box.scrollTop = kept.current;
  }, [place]);
  return (
    <>
      {(both || !shown) && (
        <div ref={list} className={both ? css.list : css.detail} onScrollCapture={(event) => { kept.current = (event.target as Element).scrollTop; }}>
          <SettingsList selected={shown} />
        </div>
      )}
      {shown && (
        <div className={css.detail} onClickCapture={use} onInputCapture={use}>
          <Boundary key={shown}><SettingsPage pc={pc} id={shown} rest={rest} /></Boundary>
        </div>
      )}
    </>
  );
}

const Detail = ({ children }: { children: ReactNode }) => <div className={css.detail}>{children}</div>;

function SettingsPage({ pc, id, rest }: { pc: Pc; id: string; rest: string[] }) {
  const state = useLinkState();
  // The list of the PCs belongs to the app and not to this PC: it opens whatever pages the PC names.
  if (id === 'pcs') return <PcsPage rest={rest} />;
  if (!serves(state, id)) return <Missing page={id} />;
  if (id === 'paired') return <Paired rest={rest} />;
  if (id === 'activity') return <Activity />;
  if (id === 'app') return <ThisApp />;
  const area = getAreas().find((one) => one.tab === 'settings' && one.id === id);
  return area ? <AreaPage pc={pc} area={area} rest={rest} /> : <Missing />;
}

/** The page of an area, or why this PC cannot have it. */
function AreaPage({ pc, area, rest }: { pc: Pc; area: AreaDef; rest: string[] }) {
  const { caps, ready } = useLinkState();
  const reason = ready && absent(area.needs, caps, pc);          // before its first answer nobody knows what this PC has
  if (reason) return <Screen title={area.title}><Empty icon={area.icon} text={reason} /></Screen>;
  return <area.Page rest={rest} />;
}

/** An address or a button of the chat can name a page that this version, or a PC with this system, does not have. */
function Missing({ page = '' }: { page?: string }) {
  const { name } = usePc();
  const { caps } = useLinkState();
  if (caps.gnome === false && DESKTOP_PAGES.has(page)) {
    return <Screen wide><Empty text={`${name} has no desktop.`} action={<Button onClick={() => go([name, 'overview'])}>Overview</Button>} /></Screen>;
  }
  return <Screen wide><Empty text={`There is no such page on ${name}.`} action={<Button onClick={() => go([])}>Your PCs</Button>} /></Screen>;
}

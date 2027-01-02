import { useEffect, useRef } from 'react';
import { ChangeBar } from '../act/ChangeBar.tsx';
import { Watcher } from '../act/Watcher.tsx';
import { Button } from '../kit/Button.tsx';
import { Home } from '../pages/Home.tsx';
import { SearchPage } from '../search/SearchPage.tsx';
import { findLink, getAreas, getLinks } from '../state/app.ts';
import { useAllStates, usePcs } from '../state/hooks.ts';
import { usePath } from '../state/nav.ts';
import { useMeasure, useSize } from '../state/size.ts';
import { useShownMain } from '../telegram/buttons.ts';
import { inTelegram, isPhone } from '../telegram/telegram.ts';
import { APP_NAME } from '../name.ts';
import { LoginPage } from '../login/LoginPage.tsx';
import { ConnectPage } from '../pages/Connect.tsx';
import { useLoginPage } from '../state/login.ts';
import { Banners } from './Banners.tsx';
import { Boundary } from './Boundary.tsx';
import { JobStrip } from './JobStrip.tsx';
import { Overlays, Toasts } from './Overlays.tsx';
import { PcPage } from './PcPage.tsx';
import css from './shell.module.css';
import { StateLine } from './StateLine.tsx';
import { SearchBar, TabBar } from './TabBar.tsx';
import { TopLine } from './TopLine.tsx';
import { useKeys } from './useKeys.ts';
import { useTelegram } from './useTelegram.ts';

/** The frame of the app: where he is, what waits, and the bars around it. Its layout follows its own width. */
export function Shell() {
  const box = useRef<HTMLDivElement>(null);
  const under = useRef<HTMLDivElement>(null);
  useMeasure(box, under);
  const size = useSize();
  const path = usePath();
  const pcs = usePcs();
  const states = useAllStates();
  const pc = pcs.find(({ name }) => name === path[0]) ?? null;
  // Nothing is connected yet: the first thing to do fills the page.
  const links = getLinks();
  const fresh = links.length > 0 && links.every((link) => states.get(link.pc.name)?.state === 'unpaired');
  useKeys();
  useTelegram(path);
  useEffect(() => { document.title = pc ? `${pc.name} · ${APP_NAME}` : APP_NAME; }, [pc]);

  const login = useLoginPage();
  const turnedAway = pc && (path[1] === 'connect' || states.get(pc.name)?.state === 'unpaired');
  const connecting = login ? null : fresh ? (pc && findLink(pc.name) ? pc : links[0].pc) : turnedAway ? pc : null;
  const alone = login !== null || connecting !== null;      // nothing of the app around it
  const phone = size === 'phone';
  return (
    <div ref={box} className={css.app} data-size={size}>
      {!phone && !alone && <TopLine pc={pc} path={path} />}
      <main className={css.main}>
        <Banners />
        <div className={css.page}>
          {login ? <LoginPage how={login} />
            : connecting ? <ConnectPage key={connecting.name} pc={connecting} /> : pc ? <PcPage key={pc.name} pc={pc} path={path.slice(1)} /> : <Boundary><Home /></Boundary>}
        </div>
        <div ref={under} className={css.under}>
          <ChangeBar />
          <MainBar />
          {phone && !alone && (pc ? <div className={css.dock}><JobStrip /><Strips /><TabBar pc={pc} path={path} /></div> : <><div className={css.going}><Strips /></div><SearchBar /></>)}
        </div>
      </main>
      {!phone && !alone && <><JobStrip /><Strips /></>}
      {!phone && !alone && !isPhone && <StateLine pc={pc} />}
      <SearchPage />
      <Watcher />
      <Overlays />
      <Toasts />
    </div>
  );
}

/** What the areas say on every page: files on their way. */
const Strips = () => <>{getAreas().map(({ id, Strip }) => Strip && <Boundary key={id}><Strip /></Boundary>)}</>;

/** Telegram's bottom buttons, for a browser. */
function MainBar() {
  const main = useShownMain();
  if (!main || inTelegram) return null;
  return (
    <div className={css.mainBar}>
      {main.secondary && <Button onClick={main.secondary.onClick}>{main.secondary.text}</Button>}
      <Button kind="primary" busy={main.busy} disabled={main.disabled} onClick={main.onClick}>{main.text}</Button>
    </div>
  );
}

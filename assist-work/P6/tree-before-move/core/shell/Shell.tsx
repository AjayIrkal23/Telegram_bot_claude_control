import { useEffect, useRef } from 'react';
import { ChangeBar } from '../act/ChangeBar.tsx';
import { Watcher } from '../act/Watcher.tsx';
import { Button } from '../kit/Button.tsx';
import { pcColors } from '../kit/PcBadge.tsx';
import { Home } from '../pages/Home.tsx';
import { SearchPage } from '../search/SearchPage.tsx';
import { findLink, getAreas, getLinks } from '../state/app.ts';
import { useAllStates, usePcs } from '../state/hooks.ts';
import { usePath } from '../state/nav.ts';
import { useMeasure, useSize } from '../state/size.ts';
import { useShownMain } from '../telegram/buttons.ts';
import { inTelegram } from '../telegram/telegram.ts';
import { APP_NAME } from '../name.ts';
import { ConnectPage } from '../pages/Connect.tsx';
import { Banners } from './Banners.tsx';
import { JobStrip } from './JobStrip.tsx';
import { Overlays, Toasts } from './Overlays.tsx';
import { PcPage } from './PcPage.tsx';
import css from './shell.module.css';
import { Sidebar } from './Sidebar.tsx';
import { TabBar } from './TabBar.tsx';
import { tintFor } from './theme.ts';
import { useKeys } from './useKeys.ts';
import { useTelegram } from './useTelegram.ts';

/** The frame of the app: where he is, what waits, and the bars around it. Its layout follows its own width. */
export function Shell() {
  const box = useRef<HTMLDivElement>(null);
  const foot = useRef<HTMLDivElement>(null);
  useMeasure(box, foot);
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
  useEffect(() => {
    tintFor(pc);
    document.title = pc ? `${pc.name} · ${APP_NAME}` : APP_NAME;
  }, [pc]);

  const turnedAway = pc && (path[1] === 'connect' || states.get(pc.name)?.state === 'unpaired');
  const connecting = fresh ? (pc && findLink(pc.name) ? pc : links[0].pc) : turnedAway ? pc : null;
  return (
    <div ref={box} className={css.app} data-size={size}>
      {size !== 'phone' && !connecting && <Sidebar pc={pc} size={size} />}
      <main className={css.main} data-pc={pc && !connecting ? pc.name : undefined} style={pc && !connecting ? pcColors(pc) : undefined}>
        <Banners />
        <div className={css.page}>
          {connecting ? <ConnectPage key={connecting.name} pc={connecting} /> : pc ? <PcPage key={pc.name} pc={pc} path={path.slice(1)} /> : <Home />}
        </div>
        <JobStrip />
        {!connecting && getAreas().map(({ id, Strip }) => Strip && <Strip key={id} />)}
        <div ref={foot} className={css.foot}>
          <ChangeBar />
          <MainBar />
        </div>
        {size === 'phone' && !connecting && <TabBar pc={pc} path={path} />}
      </main>
      <SearchPage />
      <Watcher />
      <Overlays />
      <Toasts />
    </div>
  );
}

/** Telegram's bottom buttons, for a browser. */
function MainBar() {
  const main = useShownMain();
  if (!main || inTelegram) return null;
  const color = main.color ? { '--fill': main.color.fill, '--on-fill': main.color.text } as React.CSSProperties : undefined;
  return (
    <div className={css.mainBar} style={color}>
      {main.secondary && <Button onClick={main.secondary.onClick}>{main.secondary.text}</Button>}
      <Button kind="primary" busy={main.busy} disabled={main.disabled} onClick={main.onClick}>{main.text}</Button>
    </div>
  );
}

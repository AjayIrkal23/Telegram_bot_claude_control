import { createRoot, type Root } from 'react-dom/client';
import { lockEverything } from './act/lockAll.ts';
import { Keyring, indexedDbStore, memoryStore, type KeyStore } from './net/keyring.ts';
import { PcLink } from './net/link.ts';
import { wirePasses } from './net/pass.ts';
import { keep, keepForToday } from './state/keep.ts';
import { watchPcs } from './state/pcs.ts';
import { offerNext } from './pwa/offers.tsx';
import { Whole } from './pwa/Started.tsx';
import { followLaunches, startWorker } from './pwa/worker.ts';
import { getConfig, reachable, startApp } from './state/app.ts';
import { back, firstPath, startNav } from './state/nav.ts';
import { toast } from './state/overlays.ts';
import { followPrefs } from './state/prefs.ts';
import { setActive } from './state/visible.ts';
import { catchInstall } from './shell/install.ts';
import { afterReload, checkBuild, watchBuild } from './shell/newBuild.ts';
import { Shell } from './shell/Shell.tsx';
import { startTheme } from './shell/theme.ts';
import { startView } from './shell/view.ts';
import { KNOWN, Unstarted } from './shell/Unstarted.tsx';
import { bindTelegramButtons } from './telegram/buttons.ts';
import { at, inTelegram, platform, tg } from './telegram/telegram.ts';
import type { AreaDef } from './types/area.ts';
import type { Link } from './types/link.ts';
import type { Config } from './types/pc.ts';

const AGAIN_MS = 5000;

/** Where keys live. A private window has no database: then they last as long as the page. */
async function keyStore(): Promise<KeyStore> {
  const kept = indexedDbStore();
  try {
    await kept.get('device');
    return kept;
  } catch {
    return memoryStore();
  }
}

/** The page came, so its PC was there a moment ago: it is asked until it answers, and says so meanwhile. */
async function readConfig(root: Root): Promise<Config> {
  let still: Date | undefined;
  for (let pressed = false; ;) {
    try {
      const answer = await fetch('/config.json', { cache: 'no-store' });
      if (answer.ok) return await answer.json() as Config;
    } catch { /* asked again below */ }
    if (pressed) still = new Date();
    pressed = await new Promise<boolean>((again) => {
      root.render(<Unstarted still={still} onRetry={() => again(true)} />);
      window.setTimeout(() => again(false), AGAIN_MS);
    });
  }
}

function enterTelegram(): void {
  tg!.ready();
  tg!.expand();
  if (!at('8.0')) return;
  tg!.onEvent('activated', () => setActive(true));
  tg!.onEvent('deactivated', () => setActive(false));
}

/**
 * What each new session brings along: maybe another version of the page, and the name under which this browser, if it is kept,
 * holds things of the PC. Each unlock: notifications, and one offer.
 */
function followSessions(link: Link, keyring: Keyring): void {
  let session = '';
  let open = false;
  link.subscribe(() => {
    const { ready, unlocked, guest, temp } = link.get();
    if (unlocked !== open) {
      open = unlocked;
      if (open) void offerNext(link);
    }
    if (!ready || ready.sid === session) return;
    session = ready.sid;
    void checkBuild();
    if (!guest && !temp) void keyring.follow(link.pc, true).catch(() => {});
  });
}

/**
 * A browser that is "Only for today" keeps nothing: what it remembers stays in memory, and no service worker is set up for
 * it. Otherwise the worker comes with the first session of a key that is kept.
 */
export function followKeeping(links: Link[]): void {
  let working = false;
  links.forEach((link) => link.subscribe(() => {
    const { ready, guest, temp } = link.get();
    if (!ready) return;
    if (guest || temp) { keepForToday(); return; }
    if (working) return;
    working = true;
    keep.setItem(KNOWN, JSON.stringify(getConfig().pcs.map(({ name, host }) => ({ name, host }))));
    void startWorker();
  }));
}

/** `?view=lock` asks the question of Lock everything as soon as a PC is there to lock. */
function askToLock(links: Link[]): void {
  let asked = false;
  const look = () => {
    if (asked || !links.some((link) => ['ready', 'locked'].includes(link.get().state))) return;
    asked = true;
    void lockEverything();
  };
  links.forEach((link) => link.subscribe(look));
}

export async function start(element: HTMLElement, areas: AreaDef[]): Promise<void> {
  startTheme();
  startView();
  if (inTelegram) enterTelegram();
  else catchInstall();
  const root = createRoot(element);
  const config = await readConfig(root);
  const keyring = new Keyring(await keyStore());
  const door = { platform, initData: inTelegram ? tg!.initData : '' };
  const links = reachable(config).map((pc) => new PcLink(pc, keyring, door));
  startApp(config, links, areas);
  // Before any page reads what is kept: a PC that got another name brings it along.
  for (const { pc } of links) await keyring.follow(pc, false).catch(() => {});
  wirePasses(links, config.pc, keyring);
  followKeeping(links);
  watchPcs(keyring);
  watchBuild();
  bindTelegramButtons(back);
  // Loaded anew, the window still knows where he was, and the address is an old one.
  if (!history.state && new URLSearchParams(window.location.search).get('view') === 'lock') askToLock(links);
  startNav(firstPath(window.location.search, links.map((link) => link.pc.name)));
  for (const link of links) {
    followSessions(link, keyring);
    followPrefs(link);
    void link.connect();
  }
  followLaunches();
  root.render(<Whole><Shell /></Whole>);
  if (afterReload()) toast('Updated.');
}

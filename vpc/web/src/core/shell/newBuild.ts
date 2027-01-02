import changes from '../../../../changes.json';
import { APP_NAME } from '../name.ts';
import { renewWorkers } from '../pwa/worker.ts';
import { holds } from '../state/hold.ts';
import { toast } from '../state/overlays.ts';
import { store } from '../state/store.ts';
import { isVisible, onVisible } from '../state/visible.ts';
import type { News } from '../types/pc.ts';

/**
 * The version of the script that runs here: the build puts it in. Never what `config.json` says, because that is always the newest of
 * the PC: a page that came out of some cache would take itself for the new one.
 */
export const OWN_BUILD: string = changes[0].build;

/** The PC delivers another version than the one that runs here (contracts 20.3): which, and what is new in it. */
export const newBuild = store<{ build: string; what: string[] } | null>(null);
/** The page was loaded anew for a version that did not come. */
export const notArrived = store(false);
/** What an open page says when a part of it is gone after an update (contracts 28). */
export const GONE = `${APP_NAME} is newer now. Load it again.`;
/** The pages on view that say it themselves (`Boundary.tsx`): then a line at the bottom would say it twice. */
export const saying = { pages: 0 };

const LINES = 10;
const EVERY_MS = 10 * 60_000;
const FRONT_MS = 60_000;
const KEY = 'vpc.update';

/** "2026-12-24.1" as a number that grows, 0 for what is none: then nothing is offered. */
export const rank = (build: unknown): number => {
  const found = typeof build === 'string' && /^(\d{4})-(\d\d)-(\d\d)\.(\d{1,4})$/.exec(build);
  return found ? Number(found[1] + found[2] + found[3]) * 10_000 + Number(found[4]) : 0;
};

const newer = (news: News[] = []): string[] =>
  news.filter(({ build }) => rank(build) > rank(OWN_BUILD)).sort((a, b) => rank(b.build) - rank(a.build)).flatMap(({ what }) => what).slice(0, LINES);

let asked = 0;

export async function checkBuild(): Promise<void> {
  asked = Date.now();
  try {
    const { build, changes: news } = await (await fetch('/config.json', { cache: 'no-store' })).json() as { build: string; changes?: News[] };
    if (!rank(build) || build === OWN_BUILD) { newBuild.set(null); return; }
    if (newBuild.get()?.build === build) return;
    newBuild.set({ build, what: newer(news) });
    await renewWorkers();
  } catch { /* the next look asks again */ }
}

/** Vite says so for every part that is loaded late, also one of an area: after an update it is gone for good. */
async function partGone(): Promise<void> {
  await checkBuild();
  if (newBuild.get() && !saying.pages) toast(GONE, 'warn');
}

/** Every 10 minutes while somebody looks, and when he comes back to the app. `start.tsx` also asks after each new connection. */
export function watchBuild(): void {
  window.setInterval(() => { if (isVisible()) void checkBuild(); }, EVERY_MS);
  onVisible((visible) => { if (visible && Date.now() - asked >= FRONT_MS) void checkBuild(); });
  window.addEventListener('vite:preloadError', () => { void partGone(); });
}

/** At his tap, never by itself. The page he is on stands in the history of the window, and the unlock belongs to the device. */
export function reload(): void {
  try { sessionStorage.setItem(KEY, OWN_BUILD); } catch { /* then "Updated." is not said */ }
  loadAgain();
}

export function loadAgain(): void {
  // He has just said yes, or nothing is held: the question of the browser (`state/hold.ts`) would be a second one.
  if (holds.get()) window.addEventListener('beforeunload', (event) => event.stopImmediatePropagation(), { capture: true });
  window.location.reload();
}

/** Once after `reload`: whether another version runs now. Null: the page was opened in the ordinary way. */
export function afterReload(): boolean | null {
  let before: string | null = null;
  try {
    before = sessionStorage.getItem(KEY);
    sessionStorage.removeItem(KEY);
  } catch { /* no storage, no note */ }
  if (before === null) return null;
  if (before === OWN_BUILD) notArrived.set(true);
  return before !== OWN_BUILD;
}

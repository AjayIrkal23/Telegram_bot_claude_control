import changes from '../../../../changes.json';
import { renewWorkers } from '../pwa/worker.ts';
import { holds } from '../state/hold.ts';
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

const LINES = 10;
const EVERY_MS = 10 * 60_000;
const FRONT_MS = 60_000;
const KEY = 'vpc.update';

/** "2026-12-24.1" as a number that grows, 0 for what is none: then nothing is offered. */
const rank = (build: unknown): number => {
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

/** Every 10 minutes while somebody looks, and when he comes back to the app. `start.tsx` also asks after each new connection. */
export function watchBuild(): void {
  window.setInterval(() => { if (isVisible()) void checkBuild(); }, EVERY_MS);
  onVisible((visible) => { if (visible && Date.now() - asked >= FRONT_MS) void checkBuild(); });
}

/** At his tap, never by itself. The page he is on stands in the history of the window, and the unlock belongs to the device. */
export function reload(): void {
  try { sessionStorage.setItem(KEY, OWN_BUILD); } catch { /* then "Updated." is not said */ }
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

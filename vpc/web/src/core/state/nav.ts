import { flushSync } from 'react-dom';
import { useSyncExternalStore } from 'react';
import { isSlow } from '../telegram/telegram.ts';
import { runBack, showBack } from '../telegram/buttons.ts';
import { getAreas, getConfig } from './app.ts';

/**
 * Where he is: `[]` Home, `[pc, tab]`, `[pc, 'settings', page, …rest]`, `[pc, 'connect']`. In memory and in the History
 * API's state, never in the address: Telegram passes its launch data in the hash, and the door serves two addresses only.
 */
type Entry = { path: string[]; depth: number; host?: string };   // `host`: of the PC of the page, which a rename does not change

let entry: Entry = { path: [], depth: 0 };      // the page that is drawn
let latest = entry;                             // the page he has chosen: a transition draws it some frames later
let leaving = false;                            // the browser was asked to go back and has not done it yet
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };

export const currentPath = (): string[] => entry.path;
export const usePath = (): string[] => useSyncExternalStore(subscribe, currentPath);

export const reducedMotion = (): boolean => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

function show(next: Entry, move: 'push' | 'pop' | 'switch'): void {
  latest = next;
  leaving = false;
  const update = () => {
    entry = next;
    showBack(next.path.length === 0);
    listeners.forEach((listener) => listener());
  };
  if (!document.startViewTransition || isSlow() || document.hidden) { update(); return; }
  document.documentElement.dataset.move = move;
  // A second move before the first has ended skips the animation, which rejects `ready`; the page is right all the same.
  document.startViewTransition(() => flushSync(update)).ready.catch(() => {});
}

const same = (a: string[], b: string[]) => a.length === b.length && a.every((part, i) => part === b[i]);

const entryOf = (path: string[], depth: number): Entry => ({ path, depth, host: getConfig().pcs.find(({ name }) => name === path[0])?.host });

/** A page that was kept from before a rename: its PC is found by the host and called by its name of now. */
function renamed(kept: Entry): Entry {
  const name = getConfig().pcs.find(({ host }) => host === kept.host)?.name;
  return name && name !== kept.path[0] ? { ...kept, path: [name, ...kept.path.slice(1)] } : kept;
}

export function go(path: string[]): void {
  if (same(path, latest.path)) return;
  const deeper = path.length > latest.path.length;
  const next = entryOf(path, latest.depth + 1);
  history.pushState(next, '');
  show(next, deeper ? 'push' : 'switch');
}

/** Takes the place of the present page, so that Back does not come here again. */
export function replace(path: string[]): void {
  const next = entryOf(path, latest.depth);
  history.replaceState(next, '');
  show(next, 'switch');
}

/** The open sheet closes first; then the page before; from a page that the app opened with, the one above it. */
export function back(): void {
  if (runBack()) return;
  const { path, depth } = latest;
  if (depth > 0) {
    if (!leaving) history.back();
    leaving = true;
  } else if (path.length) replace(path.length > 2 ? path.slice(0, -1) : []);
}

function popped(event: PopStateEvent): void {
  const target = event.state as Entry | null;
  if (runBack()) {                  // the gesture closed a sheet: stay on this page
    history.pushState(latest, '');
    leaving = false;
    return;
  }
  show(target && Array.isArray(target.path) ? renamed(target) : { path: [], depth: 0 }, 'pop');
}

export function startNav(first: string[]): void {
  const kept = history.state as Entry | null;
  entry = latest = kept && Array.isArray(kept.path) ? renamed(kept) : entryOf(first, 0);
  leaving = false;
  history.replaceState(entry, '');
  showBack(entry.path.length === 0);
  window.addEventListener('popstate', popped);      // the same function is added once, however often this runs
}

const TAB_PAGES = new Set(['overview', 'screen', 'terminal', 'files']);
/** Pages of the files area: what went through, files that another app shared, files for the chat. */
const FILE_PAGES = new Set(['transfers', 'share', 'chat-files']);

const CORE_PAGES = new Set(['paired', 'approve', 'activity', 'app', 'pcs']);

/** A page inside a tab (the editor, in Files) is not one that an address can open. */
const knowsPage = (id: string): boolean => CORE_PAGES.has(id)
  || getAreas().some((area) => area.id === (FILE_PAGES.has(id) ? 'files' : id) && (area.tab === 'settings' || area.id === area.tab));

/**
 * The page that `?pc=<name>&view=<id>` names (contracts 17): a button in the chat, a shortcut, a notification. An address opens a
 * page and never runs anything; `view=lock` is Home, where the question of Lock everything then opens (`start.tsx`). Anybody can write
 * one, so a page that this app does not know is Home too.
 */
export function firstPath(search: string, names: string[], knows = knowsPage): string[] {
  const query = new URLSearchParams(search);
  const pc = names.find((name) => name === query.get('pc'));
  const view = query.get('view');
  if (view === 'lock' || (view && !knows(view))) return [];
  if (!view) return pc ? [pc, 'overview'] : [];
  let page = ['settings', view];
  if (view === 'approve') page = ['settings', 'paired', 'approve'];
  else if (TAB_PAGES.has(view)) page = [view];
  else if (FILE_PAGES.has(view)) page = ['files', view];
  return [pc ?? names[0], ...page];
}

import type { ReactElement } from 'react';
import { store } from './store.ts';

export type Overlay = { id: number; element: ReactElement; key?: string; answer: Promise<any>; over: boolean };
export type Toast = { id: number; kind: 'info' | 'warn'; text: string; pc?: string };

/** The sheets that the core opens by itself, over whatever page is on view. `<Overlays/>` draws them. */
export const overlays = store<Overlay[]>([]);
export const toasts = store<Toast[]>([]);

let count = 0;
const TOAST_MS = 3500;
const EXIT_MS = 220;

/** The questions that wait for him now, by number, also those in Telegram's own popup. */
export const asking = store<number[]>([]);
/** The number of the newest one: a question that a press leads to has a higher one. */
export const newest = (): number => count;

/** Notes a question that opens; what it returns is called when it is closed. */
export function asks(): () => void {
  const id = ++count;
  asking.set((list) => [...list, id]);
  return () => { if (asking.get().includes(id)) asking.set((list) => list.filter((other) => other !== id)); };
}

/**
 * Shows what `draw` returns until it calls `done`, and answers with that value. With a `key` there is one at a time: who asks for
 * it while it is open gets the same answer. `closed`: he has closed the sheet, and its answer still has to come from the PC.
 */
export function present<T>(draw: (done: (value: T) => void, closed: () => void) => ReactElement, key?: string): Promise<T> {
  const open = key && overlays.get().find((overlay) => overlay.key === key && !overlay.over);
  if (open) return open.answer;
  const closed = asks();
  const id = ++count;
  let resolve: (value: T) => void;
  const answer = new Promise<T>((done) => { resolve = done; });
  const element = draw((value) => {
    overlays.set((list) => list.map((overlay) => (overlay.id === id ? { ...overlay, over: true } : overlay)));
    closed();
    resolve(value);
    // The sheet plays its way out before it goes.
    window.setTimeout(() => overlays.set((list) => list.filter((overlay) => overlay.id !== id)), EXIT_MS);
  }, closed);
  overlays.set((list) => [...list, { id, key, element, answer, over: false }]);
  return answer;
}

/** One short line at the bottom. The same line twice in a row is one line that stays longer. */
export function toast(text: string, kind: 'info' | 'warn' = 'info', pc?: string): void {
  if (!text) return;
  const id = ++count;
  toasts.set((list) => [...list.filter((other) => other.text !== text), { id, kind, text, pc }].slice(-3));
  window.setTimeout(() => toasts.set((list) => list.filter((other) => other.id !== id)), kind === 'warn' ? TOAST_MS * 2 : TOAST_MS);
}

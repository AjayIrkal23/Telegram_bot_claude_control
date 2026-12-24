import { useEffect, useRef, useSyncExternalStore } from 'react';
import { at, tg } from './telegram.ts';

/**
 * The buttons that Telegram draws. Every `onClick` there adds one more handler for good, so each is registered once and
 * asks here what it means now. A browser has none of them: the shell draws a bar of its own from the same state.
 */
export type MainButton = {
  text: string; onClick: () => void; disabled?: boolean; busy?: boolean;
  /** Fill and text colour, for a button that belongs to a PC. */
  color?: { fill: string; text: string };
  secondary?: { text: string; onClick: () => void };
};

const backs: { run: () => void }[] = [];
const mains: { cfg: MainButton }[] = [];
const listeners = new Set<() => void>();
let atHome = true;
let goBack = () => {};
let bound = false;

const currentMain = (): MainButton | null => mains.at(-1)?.cfg ?? null;
const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };

/** The first thing that wants the way back: an open sheet, the search, else the page before. */
export function runBack(): boolean {
  const top = backs.at(-1);
  top?.run();
  return Boolean(top);
}

export function bindTelegramButtons(back: () => void): void {
  goBack = back;
  if (bound || !at('6.1')) return;
  bound = true;
  tg!.BackButton.onClick(() => goBack());
  tg!.MainButton.onClick(() => currentMain()?.onClick());
  if (at('7.10')) tg!.SecondaryButton.onClick(() => currentMain()?.secondary?.onClick());
}

/** Home shows no Back; everywhere else it has to be there, because Telegram Desktop closes the app on Escape otherwise. */
export function showBack(home: boolean): void {
  atHome = home;
  if (at('6.1')) tg!.BackButton[atHome && !backs.length ? 'hide' : 'show']();
}

export function pushBack(run: () => void): () => void {
  const entry = { run };
  backs.push(entry);
  showBack(atHome);
  return () => {
    backs.splice(backs.indexOf(entry), 1);
    showBack(atHome);
  };
}

/** While mounted, Back (Telegram's button, Android's gesture, the browser) calls `fn` in place of the page before. */
export function useBackButton(fn: (() => void) | null): void {
  const latest = useRef(fn);
  latest.current = fn;
  const on = fn !== null;
  useEffect(() => (on ? pushBack(() => latest.current?.()) : undefined), [on]);
}

function drawMain(): void {
  if (at('6.1')) {
    const cfg = currentMain();
    const main = tg!.MainButton;
    if (cfg) {
      main.setParams({
        text: cfg.text.slice(0, 64), is_visible: true, is_active: !cfg.disabled && !cfg.busy,
        color: cfg.color?.fill ?? false, text_color: cfg.color?.text ?? false,
      });
      if (cfg.busy) main.showProgress(); else main.hideProgress();
    } else main.setParams({ is_visible: false });
    if (at('7.10')) {
      const second = cfg?.secondary;
      tg!.SecondaryButton.setParams(second ? { text: second.text.slice(0, 64), is_visible: true, position: 'left' } : { is_visible: false });
    }
  }
  listeners.forEach((listener) => listener());
}

/** The big button at the bottom. The one that came last is shown; `null` shows none. */
export function useMainButton(cfg: MainButton | null): void {
  const entry = useRef<{ cfg: MainButton } | null>(null);
  const shown = cfg !== null;
  useEffect(() => {
    if (!shown) return undefined;
    const mine = entry.current = { cfg: cfg! };
    mains.push(mine);
    drawMain();
    return () => {
      mains.splice(mains.indexOf(mine), 1);
      entry.current = null;
      drawMain();
    };
  // The button is pushed once; the effect below keeps what it says up to date.
  }, [shown]);
  useEffect(() => {
    if (!entry.current || !cfg) return;
    entry.current.cfg = cfg;
    drawMain();
  }, [cfg?.text, cfg?.disabled, cfg?.busy, cfg?.secondary?.text, cfg?.color?.fill]);
  useEffect(() => { if (entry.current && cfg) entry.current.cfg = cfg; });   // the handlers of this render
}

/** For the bar that a browser gets in place of Telegram's buttons. */
export const useShownMain = (): MainButton | null => useSyncExternalStore(subscribe, currentMain);

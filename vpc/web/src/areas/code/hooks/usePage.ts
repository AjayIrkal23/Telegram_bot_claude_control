import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react';
import type { Room, Typing } from '../types/page.ts';

/** How much room the page itself has, in the size of his letters: from 960 px it is a computer's, below 600 a phone's. */
export function useRoomOf(box: RefObject<HTMLElement | null>): Room {
  const [room, setRoom] = useState<Room>('phone');
  useLayoutEffect(() => {
    const look = () => {
      const width = (box.current?.clientWidth ?? 0) / ((parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) / 16);
      setRoom(width >= 960 ? 'wide' : width >= 600 ? 'middle' : 'phone');
    };
    look();
    const watch = new ResizeObserver(look);
    if (box.current) watch.observe(box.current);
    return () => watch.disconnect();
  }, [box]);
  return room;
}

const TAP_MS = 250;
/**
 * Whether he types. That he has stopped is believed a moment later: a tap on a button takes the cursor out of the text first, and if the page then moved back below the
 * bars of the app, the tap would land beside the button.
 */
export function useTyping(): [Typing, (typing: Typing) => void] {
  const [typing, setTyping] = useState<Typing>(null);
  const timer = useRef(0);
  useEffect(() => () => clearTimeout(timer.current), []);
  return [typing, useCallback((next) => {
    clearTimeout(timer.current);
    if (next) setTyping(next); else timer.current = window.setTimeout(() => setTyping(null), TAP_MS);
  }, [])];
}

export type PageKey = 'save' | 'find' | 'search' | 'names' | 'line' | 'terminal' | 'next' | 'previous';

export function pageKey({ key, code, ctrlKey, metaKey, shiftKey, altKey }: Pick<KeyboardEvent, 'key' | 'code' | 'ctrlKey' | 'metaKey' | 'shiftKey' | 'altKey'>): PageKey | null {
  if (key === 'F3') return shiftKey ? 'previous' : 'next';
  if (!(ctrlKey || metaKey) || altKey) return null;
  if (code === 'Backquote' && !shiftKey) return 'terminal';
  const letter = key.toLowerCase();
  if (shiftKey) return letter === 'f' ? 'search' : null;
  return ({ s: 'save', f: 'find', p: 'names', g: 'line' } as const)[letter as 's'] ?? null;
}

/** The keys of this page. In a terminal they go to the PC, and in a sheet to the sheet. */
export function usePageKeys(on: (key: PageKey) => void): void {
  const run = useRef(on);
  run.current = on;
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || (event.target instanceof Element && event.target.closest('[data-keys="pc"], dialog'))) return;
      const key = pageKey(event);
      if (!key) return;
      event.preventDefault();
      run.current(key);
    };
    window.addEventListener('keydown', press);
    return () => window.removeEventListener('keydown', press);
  }, []);
}

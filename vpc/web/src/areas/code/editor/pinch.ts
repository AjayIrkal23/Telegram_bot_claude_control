import { useEffect, useRef, type RefObject } from 'react';
import { isPhone } from '../../../core/index.ts';
import { FONTS } from '../lib/kept.ts';

/** An iPhone enlarges the whole page when a text below 16 px gets the cursor, and does not go back. He can still enlarge it himself. Once for a page, not for each editor. */
export function useNoZoom(): void {
  useEffect(() => {
    const meta = document.querySelector<HTMLMetaElement>('meta[name="viewport"]');
    if (!meta || !isPhone || /Android/i.test(navigator.userAgent)) return undefined;
    const before = meta.content;
    meta.content = `${before}, maximum-scale=1`;
    return () => { meta.content = before; };
  }, []);
}

/** Two fingers set the size of the type; the page itself stays as large as it is. */
export function usePinch(box: RefObject<HTMLDivElement | null>, onSize: (px: number, done: boolean) => void): void {
  const tell = useRef(onSize);
  tell.current = onSize;
  useEffect(() => {
    const element = box.current!;
    let start: { apart: number; px: number } | null = null;
    let now = 0;
    const apart = ({ touches: [a, b] }: TouchEvent) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
    const begin = (event: TouchEvent) => {
      if (event.touches.length !== 2) return;
      start = { apart: apart(event), px: parseFloat(getComputedStyle(element.querySelector('.cm-editor') ?? element).fontSize) || 13 };
    };
    const move = (event: TouchEvent) => {
      if (!start || event.touches.length !== 2) return;
      event.preventDefault();
      now = Math.min(FONTS.most, Math.max(FONTS.least, Math.round(start.px * (apart(event) / start.apart))));
      tell.current(now, false);
    };
    const end = () => { if (start && now) tell.current(now, true); start = null; now = 0; };
    element.addEventListener('touchstart', begin, { passive: true });
    element.addEventListener('touchmove', move, { passive: false });
    element.addEventListener('touchend', end);
    element.addEventListener('touchcancel', end);
    return () => {
      element.removeEventListener('touchstart', begin);
      element.removeEventListener('touchmove', move);
      element.removeEventListener('touchend', end);
      element.removeEventListener('touchcancel', end);
    };
  }, [box]);
}

import { useLayoutEffect, useRef, type RefObject, type UIEvent } from 'react';

const spots = new Map<string, number>();
/** For tests. */
export const forgetSpots = (): void => spots.clear();

/** Coming back to a folder he finds its list where he left it, as on every page that scrolls as a whole (kit/Screen.tsx). For the box around the list; `shown`: it has its rows. */
export function useSpot(place: string, shown: boolean): { ref: RefObject<HTMLDivElement | null>; onScrollCapture: (event: UIEvent) => void } {
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const list = shown && box.current?.querySelector('[role="list"]');
    if (list) list.scrollTop = spots.get(place) ?? 0;
  }, [place, shown]);
  return { ref: box, onScrollCapture: ({ target }) => { spots.set(place, (target as HTMLElement).scrollTop); } };
}

import { useEffect, type RefObject } from 'react';
import { store } from './store.ts';

/** How much room the app's box has, never which device it is: Telegram's windows on a computer open narrow and can grow. */
export type Size = 'phone' | 'rail' | 'wide';

const size = store<Size>('phone');
export const useSize = size.use;

/** `--under` on the box is how much of the page the bars at the bottom cover now: its end, what covers the window and the short messages leave room for them. */
export function useMeasure(box: RefObject<HTMLElement | null>, under: RefObject<HTMLElement | null>): void {
  useEffect(() => {
    const measure = () => {
      const width = box.current?.clientWidth ?? 0;
      const next: Size = width >= 960 ? 'wide' : width >= 600 ? 'rail' : 'phone';
      if (next !== size.get()) size.set(next);
      box.current?.style.setProperty('--under', `${under.current?.offsetHeight ?? 0}px`);
    };
    measure();
    const watch = new ResizeObserver(measure);
    if (box.current) watch.observe(box.current);
    if (under.current) watch.observe(under.current, { box: 'border-box' });
    return () => watch.disconnect();
  }, [box, under]);
}

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react';
import { haptic } from '../../../core/index.ts';
import type { Kept, Size } from '../types/view.ts';
import type { EdgeHandlers } from './Edge.tsx';
import { besideKeyboard, partAt, stepped, usualPart } from './split.ts';

export type SplitNeed = {
  sideways: boolean;
  keyboard: boolean;
  /** The default place depends on its shape. */
  monitor: Size;
  /** The box of the picture, without the frame around it. */
  picture: RefObject<HTMLElement | null>;
  kept: Kept;
  keep(patch: Partial<Kept>): void;
  /** Called at the first and the last moment of a drag, and with `null` at every step between them. */
  moved(phase: 'start' | 'end' | null): void;
};

const FLAT = 120;                    // px: a lower mouse area has no room for its two buttons

/** With its fractions: half a pixel too much would already be a strip, or bring the picture closer. */
const sizeOf = (element: HTMLElement | null): Size => {
  const { width: w, height: h } = element?.getBoundingClientRect() ?? { width: 0, height: 0 };
  return { w, h };
};

/**
 * The movable edge between picture and mouse area. While he drags, the place is written straight into the style of the box and the picture is
 * fitted again in the same event; React hears of it when he lets go.
 */
export function useSplit({ sideways, keyboard, monitor: { w, h }, picture, kept, keep, moved }: SplitNeed) {
  const box = useRef<HTMLDivElement>(null);
  const own = sideways ? kept.sideways : kept.upright;               // `null`: the default
  const before = useRef(0);                                          // the free room without the keyboard
  const forNow = useRef<number | null>(null);                        // where he put it while the keyboard is open: only for so long
  const now = useRef(own ?? 0);
  const [part, setPart] = useState(own ?? 0);                        // the first place is set before anything is drawn
  const free = useCallback(() => sizeOf(box.current)[sideways ? 'w' : 'h'], [sideways]);
  const usual = useCallback(() => {
    const { w: wide } = sizeOf(box.current);
    return usualPart(sideways, { w: wide, h: before.current }, { w, h }, wide - sizeOf(picture.current).w);
  }, [sideways, w, h, picture]);

  const put = useCallback((next: number) => {
    now.current = next;
    const element = box.current;
    if (!element) return;
    const { h: high } = sizeOf(element);
    element.style.setProperty('--part', String(next));
    element.dataset.closed = String(next === 0);
    element.dataset.flat = String(!next || (sideways ? high : next * high) < FLAT);
  }, [sideways]);
  /** At rest: now React may know. */
  const rest = useCallback((next: number) => {
    put(next);
    setPart(next);
  }, [put]);
  const beside = useCallback(() => besideKeyboard(own ?? usual(), before.current, free()), [own, usual, free]);

  useLayoutEffect(() => {
    forNow.current = null;
    const fit = () => {
      if (!keyboard) before.current = free();
      rest(keyboard ? forNow.current ?? beside() : own ?? usual());
    };
    fit();
    const watch = new ResizeObserver(fit);
    if (box.current) watch.observe(box.current);
    return () => watch.disconnect();
  }, [own, keyboard, free, usual, beside, rest]);

  /** `null`: the default. */
  const settle = (next: number | null) => {
    if (keyboard) forNow.current = next;
    else keep(sideways ? { sideways: next } : { upright: next });
    rest(next ?? (keyboard ? beside() : usual()));
    moved('end');
  };
  const handlers = useRef<EdgeHandlers>(null!);
  handlers.current = {
    start: () => moved('start'),
    move: (x, y) => {
      const corner = box.current!.getBoundingClientRect();
      const next = partAt(sideways ? corner.right - x : corner.bottom - y, free());
      if (next === now.current) return;
      if ([0.25, 0.5, 0.75].includes(next) || next === 0) haptic('selection');
      put(next);
      moved(null);
    },
    end: () => settle(now.current),
    step: (larger) => settle(stepped(now.current, larger)),
    usual: () => { settle(null); haptic('selection'); },
  };
  useEffect(() => { moved('end'); }, [sideways]);                    // the picture has another box
  return { box, part, handlers };
}

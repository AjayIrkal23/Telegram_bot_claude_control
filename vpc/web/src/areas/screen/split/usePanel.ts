import { useRef } from 'react';
import type { Kept } from '../types/view.ts';
import type { EdgeHandlers } from './Edge.tsx';
import { PANEL, panelAt } from './split.ts';

/** The panel at the right on a computer: as wide as he drags it, 240 to 480 px. */
export function usePanel(kept: Kept, keep: (patch: Partial<Kept>) => void, moved: (phase: 'start' | 'end' | null) => void) {
  const box = useRef<HTMLElement>(null);
  const wide = panelAt(kept.panel ?? PANEL.usual);
  const now = useRef(wide);                                          // not set again while drawing: that happens in the middle of a drag too
  const put = (px: number) => {
    now.current = px;
    box.current?.style.setProperty('--panel', `${px}px`);
  };
  const handlers = useRef<EdgeHandlers>(null!);
  const end = (px: number | null) => { put(px ?? PANEL.usual); keep({ panel: px }); moved('end'); };
  handlers.current = {
    start: () => moved('start'),
    move: (x) => { put(panelAt(box.current!.getBoundingClientRect().right - x)); moved(null); },
    end: () => end(now.current),
    step: (larger) => end(panelAt(now.current + (larger ? PANEL.step : -PANEL.step))),
    usual: () => end(null),
  };
  return { box, wide, handlers };
}

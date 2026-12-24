import type { haptic } from '../../../core/index.ts';
import type { FingerMode, Point, Rect } from '../types/view.ts';
import type { ToPc } from '../types/wire.ts';
import type { Clicks } from './clicks.ts';
import type { GestureEvents } from './gestures.ts';
import type { Pointer } from './pointer.ts';

type HapticKind = Parameters<typeof haptic>[0];

/** Where the picture is drawn, and the view that shows a part of it. Places are those of the picture's box. */
export type FingerView = {
  rect(): Rect; pointerInBox(): Point; toMonitor(at: Point): Point; pan(dx: number, dy: number): void;
  zoom(at: Point, factor: number, dx: number, dy: number): void;
};
export type FingersNeed = {
  mode(): FingerMode; pointer: Pointer; clicks: Clicks; view: FingerView;
  send(message: ToPc): void;
  haptic(kind: HapticKind): void;
  /** The fingers began on the picture, not on the mouse area. */
  onPicture(): boolean;
};

const WHEEL = 2.5;                   // pixels of the wheel for one of the finger: 40 px are one notch
const SAME_SPOT = 30;                // px: the second tap of a double click counts as the place of the first
const SAME_MS = 600;

/** From what the fingers do to what the PC gets, for each mode (the table of ui-screen.md 2). */
export function fingers({ mode, pointer, clicks, send, haptic: buzz, view, onPicture }: FingersNeed): GestureEvents {
  let first: Point = { x: 0, y: 0 };
  let tapped = { x: 0, y: 0, at: -Infinity };
  let scrolls = false;                                               // the pointer stands where the finger began
  const touch = () => mode() === 'touch';
  const looks = () => mode() === 'look';
  const goTo = (at: Point) => { if (touch()) pointer.to(view.toMonitor(at)); };
  const wheel = (dx: number, dy: number) => send({ t: 'wheel', dx: -dx * WHEEL, dy: -dy * WHEEL, unit: 'px' });
  /** `false`: it was no click, because he only looks or drags something. */
  const click = (button: number, at: Point, kind: HapticKind): boolean => {
    if (looks() || clicks.drags) return false;
    goTo(at);
    buzz(kind);
    clicks.click(button);
    return true;
  };

  return {
    begin: (x, y) => { first = { x, y }; scrolls = false; },
    drag: (dx, dy, ms) => {
      if (looks()) view.pan(dx, dy);
      else if (!touch()) pointer.by(dx, dy, ms, view.rect());
      else {
        if (!scrolls) { goTo(first); pointer.settle(); }
        scrolls = true;
        wheel(dx, dy);
      }
    },
    press: (x, y) => {
      if (looks()) return;
      const now = performance.now();
      const near = now - tapped.at < SAME_MS && Math.hypot(x - tapped.x, y - tapped.y) < SAME_SPOT;
      tapped = near ? { ...tapped, at: now } : { x, y, at: now };
      goTo(tapped);
      clicks.tapDown();
    },
    carry: (dx, dy, ms, x, y) => {
      if (looks()) return;
      if (touch()) goTo({ x, y }); else pointer.by(dx, dy, ms, view.rect());
    },
    release: () => clicks.tapUp(),
    hold: (x, y) => click(2, { x, y }, 'medium'),
    tap: (count, x, y) => { click(count === 2 ? 2 : 1, { x, y }, 'light'); },
    pair: (dx, dy) => { if (mode() === 'trackpad') wheel(dx, dy); else view.pan(dx, dy); },
    pinch: (factor, dx, dy, x, y) => {
      if (onPicture()) view.zoom({ x, y }, factor, dx, dy);
      else view.zoom(view.pointerInBox(), factor, 0, 0);
    },
  };
}

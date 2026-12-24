/** Fingers on a terminal. xterm.js scrolls by touch, but gives no click for a tap, knows no long press and no two fingers. */
export type TouchEvents = { tap(x: number, y: number): void; hold(): void; pinch(factor: number, done: boolean): void; back(): void };

const STILL = 10;                       // pixels that a finger may move and still tap
const HOLD_MS = 550;
const BACK = 28;                        // so far down before the history opens
const GESTURE = '-xterm-gesturechange';

const apart = ({ touches: [a, b] }: TouchEvent): number => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);

/** `mine`: whether a swipe is the history's, because no program wants it. */
export function bindTouch(host: HTMLElement, mine: () => boolean, on: TouchEvents): () => void {
  let start: { x: number; y: number } | null = null;
  let timer = 0;
  let wide = 0;
  let factor = 1;
  let down = 0;
  const stop = () => { clearTimeout(timer); start = null; };

  const begin = (event: TouchEvent) => {
    stop();
    down = 0;
    if (event.touches.length === 2) { [wide, factor] = [apart(event), 1]; return; }
    if (event.touches.length > 2) return;
    const [{ clientX: x, clientY: y }] = event.touches;
    start = { x, y };
    timer = window.setTimeout(() => { stop(); on.hold(); }, HOLD_MS);
  };
  const move = (event: TouchEvent) => {
    if (wide && event.touches.length === 2) {
      event.preventDefault();
      event.stopPropagation();
      factor = apart(event) / wide;
      on.pinch(factor, false);
      return;
    }
    const [{ clientX, clientY }] = event.touches;
    if (start && Math.hypot(clientX - start.x, clientY - start.y) > STILL) stop();
  };
  const end = (event: TouchEvent) => {
    if (wide) { if (event.touches.length < 2) { wide = 0; on.pinch(factor, true); } return; }
    const tapped = start;
    stop();
    if (tapped) on.tap(tapped.x, tapped.y);
  };
  // xterm would make arrow keys of a swipe, and those walk through the shell's own history.
  const swipe = (event: Event) => {
    if (wide) { event.stopPropagation(); return; }
    if (!mine()) return;
    event.stopPropagation();
    down += (event as Event & { translationY: number }).translationY;
    if (down > BACK) { down = -Infinity; on.back(); }
  };
  const quiet = (event: Event) => event.preventDefault();

  host.addEventListener('touchstart', begin, { capture: true, passive: true });
  host.addEventListener('touchmove', move, { capture: true, passive: false });
  host.addEventListener('touchend', end, { capture: true, passive: true });
  host.addEventListener('touchcancel', stop, { capture: true, passive: true });
  host.addEventListener(GESTURE, swipe, true);
  host.addEventListener('contextmenu', quiet);
  return () => {
    stop();
    host.removeEventListener('touchstart', begin, true);
    host.removeEventListener('touchmove', move, true);
    host.removeEventListener('touchend', end, true);
    host.removeEventListener('touchcancel', stop, true);
    host.removeEventListener(GESTURE, swipe, true);
    host.removeEventListener('contextmenu', quiet);
  };
}

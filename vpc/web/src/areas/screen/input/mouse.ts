import type { Point, Rect } from '../types/view.ts';
import type { ToPc, WheelUnit } from '../types/wire.ts';
import type { Held } from './held.ts';
import type { Pointer } from './pointer.ts';

/** The bits of `event.buttons` and the numbers that the PC knows (those of `event.button`). */
const BUTTONS: [bit: number, button: number][] = [[1, 0], [2, 2], [4, 1], [8, 3], [16, 4]];
const UNITS: WheelUnit[] = ['px', 'line', 'page'];
const PINCH = 0.01;

export type MouseNeed = {
  pointer: Pointer; held: Held;
  send(message: ToPc): void;
  view: { rect(): Rect; toMonitor(at: Point): Point; zoom(at: Point, factor: number, dx: number, dy: number): void };
};
type MouseMove = { x: number; y: number; dx: number; dy: number; buttons: number };

/** A real mouse on a computer. `relative`: it is caught (pointer lock) and only says how far it went. */
export class Mouse {
  relative = false;
  #need: MouseNeed;

  constructor(need: MouseNeed) { this.#need = need; }

  /**
   * Every pointer event says which buttons are down. So a second button is seen too, for which there is no event of its own, and one that was
   * let go outside the window.
   */
  move({ x, y, dx, dy, buttons }: MouseMove): void {
    const { pointer, view, held } = this.#need;
    if (this.relative) {
      const { w, h } = view.rect();
      if (dx || dy) pointer.to({ x: pointer.at.x + dx / w, y: pointer.at.y + dy / h });
    } else pointer.to(view.toMonitor({ x, y }));
    const changed = BUTTONS.filter(([bit, button]) => Boolean(buttons & bit) !== held.pressed(button));
    if (changed.length) pointer.settle();
    for (const [bit, button] of changed) held.button(button, Boolean(buttons & bit));
  }

  /** The browser has taken the mouse away: no button stays down. */
  lost(): void { for (const [, button] of BUTTONS) this.#need.held.button(button, false); }

  /** Two fingers apart on a laptop's trackpad come as a wheel with Ctrl; that is the view. With the real Ctrl key down it is the PC's. */
  wheel(event: Pick<WheelEvent, 'deltaX' | 'deltaY' | 'deltaMode' | 'ctrlKey'>, at: Point): void {
    const { held, send, view, pointer } = this.#need;
    const { deltaMode, deltaX, deltaY } = event;        // the unit first: Firefox then keeps to it
    if (event.ctrlKey && !held.has('ControlLeft') && !held.has('ControlRight')) {
      view.zoom(at, Math.exp(-deltaY * (deltaMode ? PINCH * 16 : PINCH)), 0, 0);
      return;
    }
    if (!deltaX && !deltaY) return;
    pointer.settle();
    // A Mac (and, it is said, Windows) turns a wheel with Shift sideways. A program at the PC turns it too, by the Shift it holds, and would go up and down.
    const turned = !deltaY && (held.has('ShiftLeft') || held.has('ShiftRight'));
    send({ t: 'wheel', dx: turned ? 0 : deltaX, dy: turned ? deltaX : deltaY, unit: UNITS[deltaMode] ?? 'px' });
  }
}

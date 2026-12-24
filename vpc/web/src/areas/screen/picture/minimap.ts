import type { Point, Size } from '../types/view.ts';
import type { Surface } from './surface.ts';

export type MapParts = { map: HTMLElement; small: HTMLCanvasElement; part: HTMLElement };

const STAYS_MS = 2000;
const AGAIN_MS = 250;                // the small picture is drawn anew at most so often
const GAP = 40;                      // px around the map that count as its corner, with the room between it and the side

/**
 * The whole monitor, small, with the part that is on view, while the picture is closer. It stands in the corner in which the pointer is not, and goes
 * when nothing moves. A finger on it moves the view and nothing at the PC.
 */
export class MiniMap {
  #parts: MapParts;
  #surface: Surface;
  #source: HTMLCanvasElement;
  #context: CanvasRenderingContext2D | null;
  #size: Size = { w: 0, h: 0 };
  #low = true;
  #reach = 0;                        // px from that edge of the box: so far up or down goes its corner
  #shown = false;
  #left = false;
  #held: number | null = null;       // the finger on it
  #timer = 0;
  #drawn = -Infinity;
  #later = 0;
  #off: () => void;

  constructor(parts: MapParts, surface: Surface, source: HTMLCanvasElement) {
    [this.#parts, this.#surface, this.#source] = [parts, surface, source];
    this.#context = parts.small.getContext('2d', { alpha: false });
    this.#show(false);
    this.#side(false);
    surface.moved = () => this.#moved();
    const { map } = parts;
    const events: Record<string, (event: any) => void> = {
      pointerdown: (event: PointerEvent) => this.#down(event),
      pointermove: (event: PointerEvent) => { if (event.pointerId === this.#held) this.#look(event); },
      pointerup: (event: PointerEvent) => this.#up(event),
      pointercancel: (event: PointerEvent) => this.#up(event),
      touchstart: (event: Event) => event.preventDefault(),
      contextmenu: (event: Event) => event.preventDefault(),
    };
    for (const [name, heard] of Object.entries(events)) map.addEventListener(name, heard, { passive: false });
    this.#off = () => { for (const [name, heard] of Object.entries(events)) map.removeEventListener(name, heard); };
  }

  stop(): void {
    this.#off();
    clearTimeout(this.#timer);
    clearTimeout(this.#later);
    this.#surface.moved = () => {};
    this.#show(false);
  }

  /** A new picture has been drawn. The last one counts: after it a screen that stands still sends nothing more. */
  painted(): void {
    if (!this.#shown || this.#later) return;
    this.#later = window.setTimeout(() => { this.#later = 0; this.#draw(); }, Math.max(0, this.#drawn + AGAIN_MS - performance.now()));
  }

  #moved(): void {
    const { rect, frame, view } = this.#surface;
    clearTimeout(this.#timer);
    if (view.zoom <= 1) { this.#show(false); return; }
    if (!this.#shown) {
      this.#show(true);
      this.#draw();
    }
    const { style } = this.#parts.part;
    const [x, y] = [Math.max(0, -rect.x / rect.w), Math.max(0, -rect.y / rect.h)];
    const [w, h] = [Math.min(1, frame.box.w / rect.w), Math.min(1, frame.box.h / rect.h)];
    for (const [name, part] of [['left', x], ['top', y], ['width', w], ['height', h]] as const) style[name] = `${(part * 100).toFixed(2)}%`;
    this.#stand(this.#surface.pointerInBox(), frame.box);
    if (this.#held === null) this.#timer = window.setTimeout(() => this.#show(false), STAYS_MS);
  }

  /** It changes its corner only when the pointer comes to it, and not back before the pointer comes there. */
  #stand({ x, y }: Point, box: Size): void {
    if (this.#held !== null || (this.#low ? box.h - y : y) > this.#reach) return;
    const near = Math.min(this.#size.w + GAP, box.w / 2);            // in a narrow box it would else run to and fro
    if (this.#left ? x < near : x > box.w - near) this.#side(!this.#left);
  }

  #side(left: boolean): void {
    this.#left = left;
    this.#parts.map.dataset.side = left ? 'left' : 'right';
  }

  #show(on: boolean): void {
    const { map } = this.#parts;
    this.#shown = on;
    map.dataset.shown = String(on);
    if (!on) return;
    const { monitor, box } = this.#surface.frame;
    map.style.setProperty('--shape', String(monitor.w / monitor.h));
    const { width: w, height: h } = map.getBoundingClientRect();
    this.#size = { w, h };
    const [above, below] = [map.offsetTop, box.h - map.offsetTop - h];
    this.#low = below < above;                                       // the style says at which edge it stands
    this.#reach = Math.min(above, below) + h + GAP;
  }

  #draw(): void {
    const { small } = this.#parts;
    const { dpr } = this.#surface.frame;
    this.#drawn = performance.now();
    const [w, h] = [Math.round(this.#size.w * dpr), Math.round(this.#size.h * dpr)];
    if (!this.#context || !w || !h || !this.#source.width) return;
    if (small.width !== w || small.height !== h) [small.width, small.height] = [w, h];
    this.#context.imageSmoothingQuality = 'high';
    this.#context.drawImage(this.#source, 0, 0, w, h);
  }

  #down(event: PointerEvent): void {
    event.preventDefault();                                          // the phone's keyboard stays
    if (this.#held !== null) return;
    this.#held = event.pointerId;
    try { this.#parts.map.setPointerCapture(event.pointerId); } catch { /* it is up again already */ }
    this.#look(event);
  }

  #up(event: PointerEvent): void {
    if (event.pointerId !== this.#held) return;
    this.#held = null;
    this.#moved();
  }

  #look({ clientX, clientY }: PointerEvent): void {
    const { left, top, width, height } = this.#parts.map.getBoundingClientRect();
    this.#surface.lookAt({ x: (clientX - left) / Math.max(1, width), y: (clientY - top) / Math.max(1, height) });
  }
}

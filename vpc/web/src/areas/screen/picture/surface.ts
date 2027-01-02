import type { Axis, Point, Rect, Size, View } from '../types/view.ts';
import * as fit from './fit.ts';
import { Glide } from './glide.ts';

export type Shape = { png: string; hx: number; hy: number };

const RING = 28;                     // px of the ring's picture as a mouse pointer; the CSS draws the one for fingers
const IN_SIGHT = 0.04;               // of the box: so near to its edge the pointer comes while the view is still on its way
const MIDDLE: Point = { x: 0.5, y: 0.5 };

/**
 * The box, the canvas in it and the mark of the pointer. Everything here is written straight into the styles of the three elements, inside the
 * event that caused it: nothing of the way from a finger to the picture waits for React.
 */
export class Surface {
  /** Where the view belongs. What is seen may still be on its way there (`Glide`). */
  view: View = fit.WHOLE;
  /** The view or the pointer has moved: the small map draws itself. */
  moved: () => void = () => {};
  #glide = new Glide(() => this.#place());
  #seen: View = fit.WHOLE;
  #axis: Axis = null;
  #own = false;                      // he has pinched: that counts until the edge is moved
  #holds = true;                     // the view belongs to the pointer; false while he has moved it himself
  #box: HTMLElement;
  #canvas: HTMLElement;
  #mark: HTMLElement;
  #monitor: Size;
  #size: Size = { w: 1, h: 1 };
  #corner: Point = { x: 0, y: 0 };
  #rect: Rect = { x: 0, y: 0, w: 1, h: 1 };
  #pointer: Point | null = null;
  #shape: Shape | null = null;
  #byMouse = false;
  #resized: () => void;
  #watch: ResizeObserver;

  /** `resized`: he sees the picture larger or smaller than before. */
  constructor(parts: { box: HTMLElement; canvas: HTMLElement; mark: HTMLElement }, monitor: Size, resized: () => void) {
    [this.#box, this.#canvas, this.#mark, this.#monitor, this.#resized] = [parts.box, parts.canvas, parts.mark, monitor, () => {}];
    this.shape(null);
    this.measure();
    this.#resized = resized;
    this.#watch = new ResizeObserver(() => this.measure());
    this.#watch.observe(parts.box);
  }

  stop(): void {
    this.#watch.disconnect();
    this.#glide.stop();
  }

  /** Whether the picture comes closer when the edge gives it more room than the whole monitor needs, and along which way he pulls. */
  closer(axis: Axis): void {
    if (axis === this.#axis) return;
    this.#axis = axis;
    if (axis) this.refill(); else if (!this.#own) this.#turn(fit.WHOLE);
  }

  /** The edge was moved: what he had pinched is over, and the place of the edge says again how close the picture is. */
  refill(): void {
    if (!this.#axis) return;
    this.#own = false;
    this.#turn(this.#aimed(this.#axis));
  }

  #aimed(axis: 'x' | 'y'): View {
    const view = { x: this.view.x, y: this.view.y, zoom: fit.fillZoom(this.frame, axis), fill: true };
    return fit.follow(this.frame, view, this.#pointer ?? MIDDLE);
  }

  /** The box is another one: at once, because it is under his finger. */
  #settle(): void {
    if (this.#axis && !this.#own) this.view = this.#aimed(this.#axis);
    this.#place();
  }

  /** Softly to another view. */
  #turn(view: View): void {
    const before = this.view.zoom;
    this.view = view;
    this.#glide.from(this.#seen, view);
    this.#place();
    if (view.zoom !== before) this.#resized();
  }

  /** Where the box is and how large. Asked when a finger comes, never while it moves. */
  measure(): void {
    const { left, top, width, height } = this.#box.getBoundingClientRect();
    this.#corner = { x: left, y: top };
    const same = this.#size.w === width && this.#size.h === height;
    this.#size = { w: Math.max(1, width), h: Math.max(1, height) };
    if (same) return;
    this.#settle();
    this.#resized();
  }

  /** The monitor was given another resolution: zoom and one to one are counted from it. */
  resize(monitor: Size): void {
    if (monitor.w === this.#monitor.w && monitor.h === this.#monitor.h) return;
    this.#monitor = monitor;
    this.#settle();
    this.#resized();
  }

  /** The picture has another shape than the row of the monitor said, e.g. after it was turned. */
  shaped({ w, h }: Size): void {
    if (Math.abs(w / h - this.#monitor.w / this.#monitor.h) < 0.01) return;
    this.#monitor = { w: this.#monitor.w, h: (this.#monitor.w * h) / w };
    this.#settle();
  }

  get rect(): Rect { return this.#rect; }
  get frame(): fit.Frame { return { box: this.#size, monitor: this.#monitor, dpr: window.devicePixelRatio || 1 }; }
  /** Pixels of the display that the whole picture takes where the view belongs. */
  get shownWidth(): number { return fit.placeOf(this.frame, this.view).w * this.frame.dpr; }

  inBox({ clientX, clientY }: { clientX: number; clientY: number }): Point { return { x: clientX - this.#corner.x, y: clientY - this.#corner.y }; }
  toMonitor(at: Point): Point { return fit.toMonitor(this.#rect, at); }
  pointerInBox(): Point { return fit.toBox(this.#rect, this.#pointer ?? MIDDLE); }

  zoom(at: Point, factor: number, dx = 0, dy = 0): void {
    const before = this.view.zoom;
    this.view = fit.panBy(this.frame, fit.zoomAt(this.frame, this.#seen, at, factor), dx, dy);
    this.#own = true;
    this.#grabbed();
    if (this.view.zoom !== before) this.#resized();
  }

  pan(dx: number, dy: number): void {
    this.view = fit.panBy(this.frame, { ...this.view, x: this.#seen.x, y: this.#seen.y }, dx, dy);
    this.#grabbed();
  }

  /** His fingers have the view: it is where they put it, and the pointer may be out of sight. */
  #grabbed(): void {
    this.#holds = false;
    this.#glide.stop();
    this.#place();
  }

  /** From the small map: this place of the monitor comes into the middle. */
  lookAt(spot: Point): void {
    this.#holds = false;
    this.#turn(fit.lookAt(this.frame, this.view, spot));
  }

  /** The button: the whole picture, or text as large as that of the app, around the pointer. */
  toggleZoom(): void {
    this.#own = true;
    if (this.view.zoom > 1) { this.#turn(fit.WHOLE); return; }
    const zoom = Math.max(2, fit.readable(this.frame));
    this.#turn(fit.follow(this.frame, fit.zoomAt(this.frame, this.view, this.pointerInBox(), zoom), this.#pointer ?? MIDDLE));
  }

  /**
   * The pointer is here now. `follows`: his finger moved it, and the view goes with it, softly. `told`: it was moved at the PC; then the view goes along
   * only while the picture is closer by itself. Under a real mouse it never moves, or every step would change the place that the mouse stands on.
   */
  point(at: Point, follows: boolean, told = false): void {
    this.#pointer = at;
    if (follows) this.#holds = true;
    if (this.view.zoom <= 1) { this.#drawMark(); return; }
    if (follows || (told && this.#axis && this.#holds)) {
      const view = fit.follow(this.frame, this.view, at);
      if (view !== this.view) { this.#turn(view); return; }
    }
    this.#place();
  }

  /** Where a tap would go while nothing has said where the pointer is: the mark stands there, and nothing is sent. */
  stand(at: Point): void { if (!this.#pointer) this.point(at, false); }

  /** The pointer of the PC as a picture of its own, or none: then a ring marks the place. */
  shape(shape: Shape | null): void {
    this.#shape = shape && { png: pngUrl(shape.png), hx: Math.round(Number(shape.hx)), hy: Math.round(Number(shape.hy)) };
    this.#mark.dataset.kind = shape ? 'shape' : 'ring';
    this.#mark.style.backgroundImage = this.#shape ? `url("${this.#shape.png}")` : '';
    this.#drawMark();
    this.#cursor();
  }

  /** With a mouse its own pointer looks like the PC's, so nothing lags behind; the mark is for fingers and for a caught mouse. */
  mouse(on: boolean): void {
    if (on === this.#byMouse) return;
    this.#byMouse = on;
    this.#mark.hidden = on || !this.#pointer;
    this.#cursor();
  }

  #cursor(): void {
    this.#box.style.cursor = !this.#byMouse ? '' : this.#shape
      ? `url("${this.#shape.png}") ${this.#shape.hx} ${this.#shape.hy}, default` : ringCursor(getComputedStyle(this.#mark).color);
  }

  #place(): void {
    let seen = this.#glide.shown(this.view);
    if (this.#holds && this.#pointer && seen !== this.view) {
      const near = fit.follow(this.frame, seen, this.#pointer, IN_SIGHT);
      if (near !== seen) this.#glide.from(seen = near, this.view);        // a quick finger pulls the view along
    }
    this.#seen = seen;
    this.#rect = fit.placeOf(this.frame, seen);
    const { x, y, w, h } = this.#rect;
    const { style } = this.#canvas;
    style.width = `${w}px`;
    style.height = `${h}px`;
    style.transform = `translate(${x}px, ${y}px)`;
    this.#drawMark();
    this.moved();
  }

  #drawMark(): void {
    if (!this.#pointer) return;
    const { x, y } = fit.toBox(this.#rect, this.#pointer);
    this.#mark.hidden = this.#byMouse;
    this.#mark.style.transform = `translate(${x - (this.#shape?.hx ?? 0)}px, ${y - (this.#shape?.hy ?? 0)}px)`;
  }
}

const pngUrl = (png: string): string => `data:image/png;base64,${png.replaceAll('-', '+').replaceAll('_', '/').replace(/[^\w+/]/g, '')}`;

/** A ring around the pointer that is in the picture already, as the pointer of this computer's mouse. */
function ringCursor(color: string): string {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = RING;
  const context = canvas.getContext?.('2d');
  if (!context) return 'crosshair';
  context.strokeStyle = color;
  context.lineWidth = 2;
  context.arc(RING / 2, RING / 2, RING / 2 - 2, 0, Math.PI * 2);
  context.stroke();
  return `url("${canvas.toDataURL()}") ${RING / 2} ${RING / 2}, crosshair`;
}

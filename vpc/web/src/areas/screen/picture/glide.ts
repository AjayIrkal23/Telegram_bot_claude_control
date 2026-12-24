import type { View } from '../types/view.ts';

const TAU_MS = 90;                   // after this time a third of the way is left
const STEP_MS = 50;                  // a page that was busy does not jump
const [NEAR_ZOOM, NEAR_PLACE] = [0.002, 0.0005];

const still = (): boolean => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

/**
 * Lets the view arrive softly. The view itself is where it should be at once; this keeps how far the shown one is still away from it, and lets that
 * melt. So whatever changes the view meanwhile, a finger or the edge, is never waited for and never overwritten.
 */
export class Glide {
  #zoom = 0;                         // as a logarithm: twice and half as large are equally far
  #x = 0;
  #y = 0;
  #at = 0;
  #frame = 0;
  #step: () => void;

  /** `step`: draw again. */
  constructor(step: () => void) { this.#step = step; }

  /** The view changes from `shown` to `to`, but not for the eye. */
  from(shown: View, to: View): void {
    if (still()) { this.stop(); return; }
    [this.#zoom, this.#x, this.#y] = [Math.log(shown.zoom / to.zoom), shown.x - to.x, shown.y - to.y];
    if (this.#far && !this.#frame) {
      this.#at = performance.now();
      this.#frame = requestAnimationFrame(this.#next);
    }
  }

  shown(view: View): View {
    if (!this.#far) return view;
    return { zoom: Math.max(1, view.zoom * Math.exp(this.#zoom)), x: view.x + this.#x, y: view.y + this.#y, fill: view.fill || this.#zoom !== 0 };
  }

  stop(): void {
    cancelAnimationFrame(this.#frame);
    [this.#zoom, this.#x, this.#y, this.#frame] = [0, 0, 0, 0];
  }

  get #far(): boolean { return this.#zoom !== 0 || this.#x !== 0 || this.#y !== 0; }

  #next = (): void => {
    const now = performance.now();
    const left = Math.exp(-Math.min(now - this.#at, STEP_MS) / TAU_MS);
    this.#at = now;
    this.#frame = 0;
    [this.#zoom, this.#x, this.#y] = [this.#zoom * left, this.#x * left, this.#y * left];
    if (Math.abs(this.#zoom) < NEAR_ZOOM && Math.max(Math.abs(this.#x), Math.abs(this.#y)) < NEAR_PLACE) [this.#zoom, this.#x, this.#y] = [0, 0, 0];
    else this.#frame = requestAnimationFrame(this.#next);
    this.#step();
  };
}

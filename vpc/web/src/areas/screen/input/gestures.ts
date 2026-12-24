/**
 * What fingers on a surface mean (ui-screen.md 2), without the page and without the PC. Times are those of the events, so that a page that is
 * busy for a moment does not turn a tap into a hold.
 *
 * A tap presses the button at once and lets go of it 250 ms later, unless a finger comes back in that time: then the button stays down and the
 * finger drags. So a click shows without delay, a window can be moved by "tap, then hold and move", and the PC never sees a click in front
 * of the drag, which would be a double click on the title of a window.
 */
export type GestureEvents = {
  /** The first finger. */
  begin(x: number, y: number): void;
  /** One finger moves. */
  drag(dx: number, dy: number, ms: number, x: number, y: number): void;
  /** The left button, by a tap. */
  press(x: number, y: number): void;
  /** One finger moves while that button is down. */
  carry(dx: number, dy: number, ms: number, x: number, y: number): void;
  release(): void;
  /** One finger has stood still for half a second. `false`: that means nothing now, and it may still move. */
  hold(x: number, y: number): boolean;
  /** Two or three fingers, once. */
  tap(fingers: number, x: number, y: number): void;
  /** Two fingers side by side. */
  pair(dx: number, dy: number, x: number, y: number): void;
  /** Two fingers apart or together, around x, y. */
  pinch(factor: number, dx: number, dy: number, x: number, y: number): void;
};

export const SLOP = 8;
export const TAP_MS = 250;
export const AGAIN_MS = 250;
export const HOLD_MS = 500;
const SPREAD = 12;                   // of the distance between two fingers: from there on it is a pinch
const TREMBLE = 16;                  // three fingers never stand quite still

type Finger = { x: number; y: number; fromX: number; fromY: number; at: number };
/**
 * `one`: a finger that has not moved yet. `carry`: a finger that came back after a tap. `some`: several, undecided. `done`: whatever comes
 * now belongs to nothing, until all fingers are up.
 */
type Phase = 'idle' | 'one' | 'drag' | 'carry' | 'some' | 'pair' | 'pinch' | 'done';

export class Gestures {
  #on: GestureEvents;
  #fingers = new Map<number, Finger>();
  #phase: Phase = 'idle';
  #began = 0;
  #latest = 0;                       // when the last finger came
  #most = 0;                         // fingers at once
  #still = true;                     // nothing has moved: it may be a tap
  #middle = { x: 0, y: 0, apart: 0 };
  #down = false;                     // the button, by a tap
  #timer = 0;

  constructor(on: GestureEvents) { this.#on = on; }

  /** A finger is on the surface. */
  get busy(): boolean { return this.#fingers.size > 0; }

  start(id: number, x: number, y: number, at: number): void {
    this.#fingers.set(id, { x, y, fromX: x, fromY: y, at });
    this.#latest = at;
    this.#most = Math.max(this.#most, this.#fingers.size);
    if (this.#fingers.size === 1) this.#first(x, y, at);
    else this.#more(at);
  }

  #first(x: number, y: number, at: number): void {
    clearTimeout(this.#timer);
    this.#on.begin(x, y);
    [this.#began, this.#most, this.#still] = [at, 1, true];
    this.#phase = this.#down ? 'carry' : 'one';
    if (this.#phase === 'one') this.#timer = window.setTimeout(() => { if (this.#on.hold(x, y)) this.#phase = 'done'; }, HOLD_MS);
  }

  #more(at: number): void {
    if (this.#phase === 'carry' && !this.#still) return;             // it drags something: a second finger changes nothing
    clearTimeout(this.#timer);
    if (this.#phase === 'carry') this.#up();
    if (this.#phase === 'done') return;
    if (this.#phase === 'drag' || at - this.#began > AGAIN_MS) this.#still = false;
    this.#phase = this.#fingers.size > 2 && this.#phase !== 'some' ? 'done' : 'some';
    this.#middle = this.#measure();
  }

  move(id: number, x: number, y: number, at: number): void {
    const finger = this.#fingers.get(id);
    if (!finger) return;
    const [dx, dy, ms] = [x - finger.x, y - finger.y, at - finger.at];
    if (!dx && !dy) return;
    const far = Math.hypot(x - finger.fromX, y - finger.fromY);
    if (this.#phase === 'one' || (this.#phase === 'carry' && this.#still)) {
      if (far <= SLOP) return;                                       // the hand trembles; the way so far is left out
      clearTimeout(this.#timer);
      this.#still = false;
      if (this.#phase === 'one') this.#phase = 'drag';
      Object.assign(finger, { x, y, at });
      return;
    }
    Object.assign(finger, { x, y, at });
    if (this.#phase === 'drag') this.#on.drag(dx, dy, ms, x, y);
    else if (this.#phase === 'carry') this.#on.carry(dx, dy, ms, x, y);
    else if (this.#phase === 'some') this.#decide(far);
    else if (this.#phase === 'pair' || this.#phase === 'pinch') this.#both();
  }

  /** Two fingers: do they move together, or apart? What it is first it stays. */
  #decide(far: number): void {
    if (this.#fingers.size !== 2 || this.#most !== 2) {              // three, or the rest of three that are going up
      if (far > TREMBLE) this.#still = false;
      return;
    }
    const now = this.#measure();
    const [shift, spread] = [Math.hypot(now.x - this.#middle.x, now.y - this.#middle.y), Math.abs(now.apart - this.#middle.apart)];
    if (spread > SPREAD && spread > shift) this.#phase = 'pinch';
    else if (shift > SLOP) this.#phase = 'pair';
    else return;
    this.#still = false;
    this.#middle = now;
  }

  #both(): void {
    const [before, now] = [this.#middle, this.#measure()];
    this.#middle = now;
    const [dx, dy] = [now.x - before.x, now.y - before.y];
    if (this.#phase === 'pair') this.#on.pair(dx, dy, now.x, now.y);
    else this.#on.pinch(now.apart / Math.max(1, before.apart), dx, dy, now.x, now.y);
  }

  #measure() {
    const [a, b = a] = [...this.#fingers.values()];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, apart: Math.hypot(a.x - b.x, a.y - b.y) };
  }

  end(id: number, at: number): void {
    const finger = this.#fingers.get(id);
    if (!finger) return;
    this.#fingers.delete(id);
    const last = this.#fingers.size === 0;
    if (this.#phase === 'carry' && last) this.#carried(finger, at);
    else if (this.#phase === 'one') {
      clearTimeout(this.#timer);
      if (at - this.#began <= TAP_MS) this.#tapped(finger);
    } else if (this.#phase === 'some' && last && this.#still && at - this.#latest <= TAP_MS) this.#on.tap(this.#most, finger.x, finger.y);
    else if (!last && this.#phase !== 'some' && this.#phase !== 'carry') this.#phase = 'done';     // what is left moves nothing
    if (last) this.#phase = 'idle';
  }

  #carried(finger: Finger, at: number): void {
    const again = this.#still && at - this.#began <= TAP_MS;
    this.#up();
    if (again) this.#tapped(finger);                                 // the second tap of a double click
  }

  #tapped({ x, y }: Finger): void {
    this.#down = true;
    this.#on.press(x, y);
    this.#timer = window.setTimeout(() => this.#up(), AGAIN_MS);
  }

  #up(): void {
    clearTimeout(this.#timer);
    if (!this.#down) return;
    this.#down = false;
    this.#on.release();
  }

  /** The system took the fingers away (a call, a gesture of the phone), or the app is left: nothing stays down. */
  cancel(): void {
    clearTimeout(this.#timer);
    this.#fingers.clear();
    this.#phase = 'idle';
    this.#up();
  }
}

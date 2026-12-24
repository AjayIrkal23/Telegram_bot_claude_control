import { haptic, isPhone } from '../../../core/index.ts';
import type { Surface } from '../picture/surface.ts';
import type { FingerMode, Sink } from '../types/view.ts';
import { Clicks } from './clicks.ts';
import { codeFor } from './codes.ts';
import { fingers } from './fingers.ts';
import { Gestures } from './gestures.ts';
import { Held } from './held.ts';
import { Keys } from './keys.ts';
import { Latch } from './latch.ts';
import { Mouse } from './mouse.ts';
import { Pointer } from './pointer.ts';
import { Typing } from './typing.ts';

export type HandsNeed = {
  surface: Surface;
  field: HTMLTextAreaElement;
  sink: Sink;
  /** So much waits on the line that another position would only come later. */
  full(): boolean;
  mode(): FingerMode;
  cmdIsCtrl(): boolean;
  /** More than one line asks first, so the page decides. */
  paste(text: string): void;
  /** The latches, the drag lock or the focus have changed. */
  changed(): void;
};

/** All ways of input of one viewer, and the one place that lets go of everything. */
export class Hands {
  readonly held: Held;
  readonly latch: Latch;
  readonly pointer: Pointer;
  readonly clicks: Clicks;
  readonly mouse: Mouse;
  readonly keys: Keys;
  readonly typing: Typing;
  readonly gestures: Gestures;
  readonly surface: Surface;
  /** Fingers began on the picture, not on the mouse area. */
  onPicture = false;
  /** The keyboard goes to the PC. */
  typesThere = false;
  #need: HandsNeed;

  constructor(need: HandsNeed) {
    const { surface, sink, mode, changed } = this.#need = need;
    this.surface = surface;
    const send = sink.send;
    this.held = new Held(send);
    this.latch = new Latch((code, down) => this.held.key(code, down), changed);
    this.pointer = new Pointer((x, y, sure) => {
      if (!sure && need.full()) return false;
      sink.position(x, y, sure || this.held.any);
      return true;
      // With "Touch" the pointer is under the finger: a view that went along would take the place away from under it.
    }, (at, told) => surface.point(at, (this.gestures.busy && mode() === 'trackpad') || this.mouse.relative, told));
    this.clicks = new Clicks(this.held, this.latch, this.pointer, changed);
    this.gestures = new Gestures(fingers({
      mode, pointer: this.pointer, clicks: this.clicks, send, haptic, onPicture: () => this.onPicture,
      view: {
        rect: () => surface.rect, pointerInBox: () => surface.pointerInBox(), toMonitor: (at) => surface.toMonitor(at),
        pan: (dx, dy) => surface.pan(dx, dy), zoom: (...how) => surface.zoom(...how),
      },
    }));
    this.mouse = new Mouse({
      pointer: this.pointer, held: this.held, send,
      view: { rect: () => surface.rect, toMonitor: (at) => surface.toMonitor(at), zoom: (...how) => surface.zoom(...how) },
    });
    this.keys = new Keys(this.held, need.cmdIsCtrl, () => need.field.blur());
    this.typing = new Typing(need.field, { text: (text) => this.type(text), key: (code) => this.tap(code), paste: need.paste });
  }

  /** The PC takes no input now: only the view moves. */
  get looks(): boolean { return this.#need.mode() === 'look'; }

  /** One key with those that are latched, or named here: `tap('Tab', ['AltLeft'])`. */
  tap(code: string, mods: string[] = []): void {
    if (this.looks) return;
    const all = [...new Set([...this.latch.take(), ...mods])];
    this.#need.sink.send({ t: 'tap', code, ...(all.length ? { mods: all } : {}) });
  }

  /** Letters go as text, whatever language they are in. With a latched key it is the key that counts. */
  type(text: string): void {
    if (this.looks) return;
    const key = this.latch.any ? codeFor([...text][0]) : null;
    if (!key) { this.#need.sink.send({ t: 'text', s: text }); return; }
    this.tap(key.code, key.shift ? ['ShiftLeft'] : []);
    const rest = [...text].slice(1).join('');
    if (rest) this.type(rest);
  }

  /** The field has the keyboard, or has lost it. */
  focus(on: boolean): void {
    if (this.typesThere === on) return;
    this.typesThere = on;
    this.typing.reset();
    if (!on) this.release();
    this.#need.changed();
  }

  /** The app is hidden or left, the window has lost the keyboard, a call comes in: nothing stays down. */
  release(): void {
    this.#clear();
    this.held.release();
  }

  /** The line is gone; the PC lets go by itself. */
  forget(): void {
    this.held.forget();
    this.#clear();
  }

  stop(): void {
    this.forget();
    this.pointer.stop();
  }

  #clear(): void {
    this.gestures.cancel();
    this.clicks.clear();
    this.latch.clear();
  }

  /** On a phone the field tells what was typed; a computer's keys name themselves. */
  get byText(): boolean { return isPhone; }
}

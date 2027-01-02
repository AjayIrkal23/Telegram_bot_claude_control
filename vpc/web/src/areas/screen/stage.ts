import { onAway } from './away.ts';
import { bindButton, bindField, bindSurface } from './input/bind.ts';
import { Hands } from './input/hands.ts';
import { LATCHES, type LatchKey, type LatchState } from './input/latch.ts';
import { painter } from './picture/engine.ts';
import { Keeper, type Link } from './picture/last.ts';
import { MiniMap, type MapParts } from './picture/minimap.ts';
import { onNetwork, thrift } from './picture/network.ts';
import { RateTeller, rateFor } from './picture/rate.ts';
import { Surface } from './picture/surface.ts';
import type { Quality } from './types/view.ts';
import type { Monitor } from './types/wire.ts';
import { Viewer, type ViewerNeed } from './viewer.ts';

export type StageNeed = Pick<ViewerNeed, 'open' | 'socket' | 'direct' | 'warn' | 'codecs' | 'engine' | 'player'> & {
  parts: { box: HTMLElement; canvas: HTMLCanvasElement; mark: HTMLElement; field: HTMLTextAreaElement } & MapParts;
  link: Link;
  monitor: Monitor;
  phone: boolean;
  mode(): 'trackpad' | 'touch';
  quality(): Quality;
  cmdIsCtrl(): boolean;
  /** Several lines came at once: he is asked before they go. */
  ask(text: string): void;
};

/** What the buttons around the picture show of the input. */
export type InputState = { types: boolean; dragLock: boolean; relative: boolean; zoomed: boolean; latch: Partial<Record<LatchKey, LatchState>> };

export const LONGEST = 200_000;            // characters: the PC cuts off what is more

/** Text for the PC: no control characters but new line and tab (security.md 4, rule 8). */
export const clean = (text: string): string =>
  text.replace(/\r\n?/g, '\n').replace(/[\p{Cc}\p{Cs}]/gu, (one) => (one === '\n' || one === '\t' ? one : ''));

/** One live monitor: the picture, everything that goes to the PC, and the connection between them. React only draws around it. */
export class Stage {
  readonly surface: Surface;
  readonly hands: Hands;
  readonly viewer: Viewer;
  #need: StageNeed;
  #rates: RateTeller;
  #map: MiniMap;
  #last: Keeper;
  #offs: (() => void)[];
  #input: InputState = { types: false, dragLock: false, relative: false, zoomed: false, latch: {} };
  #listeners = new Set<() => void>();

  constructor(need: StageNeed) {
    this.#need = need;
    const { parts, monitor, phone } = need;
    parts.canvas.width = 0;                                          // the picture of the monitor before this one
    parts.mark.hidden = true;
    this.surface = new Surface(parts, monitor, () => { this.#rates.changed(); this.#look(); });
    this.#rates = new RateTeller(() => rateFor(need.quality(), phone, this.#need.monitor.w, this.surface.shownWidth, thrift(phone) !== null),
      (rate) => this.viewer.send({ t: 'rate', ...rate }));
    this.#map = new MiniMap(parts, this.surface, parts.canvas);
    const paint = painter(parts.canvas);
    this.viewer = new Viewer(monitor.id, {
      ...need,
      rate: () => this.#rates.first(),
      paint: (picture) => {
        paint(picture); this.surface.shaped(picture); this.#map.painted(); this.#last.painted();
        // A tap of the mouse area clicks at the pointer, so he has to see it. Only looking never moves the pointer of the PC.
        if (need.phone && need.mode() === 'trackpad') this.surface.stand(this.hands.pointer.at);
      },
      pointer: (message) => {
        if (message.t === 'pointer') this.hands.pointer.told({ x: message.x, y: message.y });
        else if (message.t === 'cursor') this.surface.shape(message);
        else if (message.cursor === 'frame') this.surface.shape(null);
      },
      held: () => this.hands.held.any,
      release: () => this.hands.release(),
      forget: () => this.hands.forget(),
    });
    this.#last = new Keeper(need.link, parts.canvas, this.viewer);
    this.hands = new Hands({
      surface: this.surface, field: parts.field, sink: this.viewer, full: () => this.viewer.full,
      mode: () => { const { phase, control } = this.viewer.get(); return phase !== 'live' || control ? 'look' : need.mode(); },
      cmdIsCtrl: need.cmdIsCtrl, paste: (text) => this.paste(text), changed: () => this.#look(),
    });
    const letGo = () => this.hands.release();
    const caught = () => this.#caught();
    window.addEventListener('blur', letGo);
    document.addEventListener('pointerlockchange', caught);
    this.#offs = [
      bindSurface(parts.box, this.hands, true, () => this.focus()),
      bindField(parts.field, this.hands, (text) => this.paste(text)),
      onAway((away) => this.viewer.away(away)),
      onNetwork(() => this.#rates.changed()),
      () => window.removeEventListener('blur', letGo),
      () => document.removeEventListener('pointerlockchange', caught),
    ];
  }

  stop(): void {
    this.#offs.forEach((off) => off());
    this.#last.stop();
    if (document.pointerLockElement === this.#need.parts.box) document.exitPointerLock();
    this.#rates.stop();
    this.viewer.gone = true;
    this.viewer.stop();
    this.hands.stop();
    this.#map.stop();
    this.surface.stop();
  }

  input = (): InputState => this.#input;
  watch = (listener: () => void) => { this.#listeners.add(listener); return () => { this.#listeners.delete(listener); }; };
  #look(): void {
    const { typesThere: types, clicks, mouse, latch } = this.hands;
    const now: InputState = {
      types, dragLock: clicks.locked, relative: mouse.relative, zoomed: this.surface.view.zoom > 1,
      latch: Object.fromEntries(LATCHES.flatMap((code) => (latch.of(code) ? [[code, latch.of(code)!]] : []))),
    };
    if (JSON.stringify(now) === JSON.stringify(this.#input)) return;     // every step of a pinch and of the edge comes here
    this.#input = now;
    this.#listeners.forEach((listener) => listener());
  }

  /** The mouse area of a phone. It comes with "Trackpad": a picture that is there gets its ring now, because a still desktop may send no other one. */
  bindArea = (area: HTMLElement): (() => void) => {
    if (this.viewer.get().phase === 'live') this.surface.stand(this.hands.pointer.at);
    return bindSurface(area, this.hands, false, () => {});
  };

  /** [Left] (0) and [Right] (2) at its foot. */
  bindButton(element: HTMLElement, button: number): () => void { return bindButton(element, this.hands, button); }

  /** He drags the edge: the picture goes with it, and the PC hears of it once, at the end. */
  edge(moving: boolean): void {
    this.surface.measure();
    this.surface.refill();
    this.#rates.busy(moving);
  }

  /** The most that the PC may send now, in kbit/s. */
  get most(): number { return this.#rates.wanted.kbit; }

  /** The quality was changed. */
  again(): void { this.#rates.changed(); }

  /** The row of the monitor has another size: it is the same monitor, so the stage stays. */
  resized(monitor: Monitor): void {
    this.#need.monitor = monitor;
    this.surface.resize(monitor);
  }

  /** Inside a tap or click, or no phone opens its keyboard. */
  focus(): void { this.#need.parts.field.focus({ preventScroll: true }); }
  blur(): void { this.#need.parts.field.blur(); }

  /** From a paste event or the keyboard: one line goes, more are shown first. */
  paste(text: string): void {
    if (this.hands.looks) return;
    if (/\n/.test(clean(text).trimEnd())) this.#need.ask(text); else this.put(text);
  }

  put(text: string): void {
    const s = clean(text);
    if (s.length > LONGEST) this.#need.warn('This text is too long for the clipboard. Send it as a file.');
    else if (s && !this.hands.looks) this.viewer.send({ t: 'paste', s });
  }

  /** Inside a click. Not every app allows it; what it says then is told. */
  async catchMouse(on: boolean): Promise<void> {
    const { box } = this.#need.parts;
    if (!on) { document.exitPointerLock(); return; }
    try {
      try {
        await box.requestPointerLock({ unadjustedMovement: true });
      } catch (error) {
        if ((error as Error).name !== 'NotSupportedError') throw error;
        await box.requestPointerLock();
      }
    } catch {
      this.#need.warn('This app cannot catch the mouse.');
    }
  }

  #caught(): void {
    const on = document.pointerLockElement === this.#need.parts.box;
    if (on === this.hands.mouse.relative) return;
    this.hands.mouse.relative = on;
    this.surface.mouse(!on);
    if (on) this.focus(); else this.hands.release();
    this.#look();
  }
}

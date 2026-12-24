import type { Held, ToPc } from './wire.ts';

export type Size = { w: number; h: number };
export type Point = { x: number; y: number };
export type Rect = Point & Size;
/**
 * `zoom` 1 shows the whole picture. `x`, `y`: which part of the picture (0 to 1) stands in the middle of the box. `fill`: the box chose the zoom, by the
 * place of the edge; then it is taken as it is, because a step to a rounder one would be a jump under his finger.
 */
export type View = { zoom: number; x: number; y: number; fill?: boolean };
/** The way along which he gives the picture more room: `y` upright, `x` sideways. `null`: the picture stays whole. */
export type Axis = 'x' | 'y' | null;

/** What fingers do: `look` only moves the view, because the PC takes no input now. */
export type FingerMode = 'trackpad' | 'touch' | 'look';

/** The way of input to the PC. */
export type Sink = {
  send(message: ToPc): void;
  /** `sure`: in order with what follows, before a click and while something is held. */
  position(x: number, y: number, sure: boolean): void;
};

/** What became of the picture, and why it is not there. */
export type Over =
  | 'locked' | 'monitor_gone' | 'logout' | 'stopped'     // the PC says so
  | 'app_locked'                                          // the unlock of the app has run out
  | 'no_codec'                                            // this browser shows none of the codecs
  | 'refused';                                            // `screen.open` failed: `text` says why

export type ViewerState = {
  phase: 'connecting' | 'live' | 'over';
  over: Over | null;
  text: string;
  control: Held | null;
  /** Somebody at the desk moves the mouse or types now. */
  others: boolean;
  direct: boolean;
  /** The size of the picture as it comes, null before the first. */
  size: Size | null;
  listening: boolean;
  /** What lies in the PC's clipboard, after [Copy from PC]; `asked` while the answer is awaited. */
  clip: { asked: boolean; text: string | null };
};

export type Quality = 'auto' | 'sharp' | 'smooth';

/** Kept on this device for each PC. `null`: the default place. */
export type Kept = {
  monitor: string | null; mode: 'trackpad' | 'touch'; quality: Quality; cmdIsCtrl: boolean;
  /** The part of the mouse area, 0 closed. */
  upright: number | null; sideways: number | null;
  /** The picture never comes closer by itself. */
  whole: boolean;
  /** Pixels of the panel on a computer. */
  panel: number | null;
};

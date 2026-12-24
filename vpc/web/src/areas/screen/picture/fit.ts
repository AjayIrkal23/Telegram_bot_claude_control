import type { Point, Rect, Size, View } from '../types/view.ts';

/** Where the picture stands in its box, and which place of it a finger meets. Plain figures in CSS pixels, nothing of the page. */
export const WHOLE: View = { zoom: 1, x: 0.5, y: 0.5 };

const LARGEST = 3;               // CSS pixels for one of the monitor: more only shows squares
const SNAP = 0.03;               // so near to one pixel for one pixel it becomes exactly that
const EVEN = 1.002;              // less than half a pixel of a phone: the edge lies right below the whole picture, and nothing is cut off
const EDGE = 0.18;             // of the box: the pointer stays so far from its edge while the view follows

const between = (low: number, value: number, high: number): number => Math.min(high, Math.max(low, value));

/** `monitor`: its size in its own pixels. `dpr`: pixels of the display for one CSS pixel. */
export type Frame = { box: Size; monitor: Size; dpr: number };

const whole = ({ box, monitor }: Frame): number => Math.min(box.w / monitor.w, box.h / monitor.h);
export const mostZoom = (frame: Frame): number => Math.max(1, LARGEST / whole(frame));

/** CSS pixels for one pixel of the monitor. One to one with the display is exact, so that text stays as sharp as it is there. */
export function scaleOf(frame: Frame, zoom: number, snaps = true): number {
  const fitting = whole(frame);
  const scale = fitting * between(1, zoom, mostZoom(frame));
  const exact = 1 / frame.dpr;
  const near = snaps && Math.abs(scale / exact - 1) < SNAP;
  return near && (zoom > 1 || exact <= fitting) ? exact : scale;
}

/**
 * The zoom at which the picture fills the room that the edge has given it: 1 until the whole monitor fills the other way, and from there on larger with
 * every pixel, so that nothing jumps when he pulls the edge over that place.
 */
export function fillZoom(frame: Frame, axis: 'x' | 'y'): number {
  const [wide, high] = [frame.box.w / frame.monitor.w, frame.box.h / frame.monitor.h];
  const zoom = between(1, axis === 'y' ? high / wide : wide / high, mostZoom(frame));
  return zoom < EVEN ? 1 : zoom;
}

function along(box: number, picture: number, centre: number, dpr: number): number {
  const at = picture <= box ? (box - picture) / 2 : between(box - picture, box / 2 - centre * picture, 0);
  return Math.round(at * dpr) / dpr;             // on a whole pixel of the display, or everything blurs
}

/** The place of the whole picture; what of it lies outside the box is not seen. */
export function placeOf(frame: Frame, view: View): Rect {
  const { box, monitor, dpr } = frame;
  const scale = scaleOf(frame, view.zoom, !view.fill);
  const [w, h] = [Math.round(monitor.w * scale * dpr) / dpr, Math.round(monitor.h * scale * dpr) / dpr];
  return { x: along(box.w, w, view.x, dpr), y: along(box.h, h, view.y, dpr), w, h };
}

/** A place in the box as a place on the monitor, 0 to 1. Beside the picture it is the nearest edge. */
export const toMonitor = (rect: Rect, { x, y }: Point): Point => ({ x: between(0, (x - rect.x) / rect.w, 1), y: between(0, (y - rect.y) / rect.h, 1) });
export const toBox = (rect: Rect, { x, y }: Point): Point => ({ x: rect.x + x * rect.w, y: rect.y + y * rect.h });

/** The view with this place of the picture in the middle, as near as the edges allow. */
const centred = (frame: Frame, view: Pick<View, 'zoom' | 'fill'>, rect: Rect): View => ({
  ...view,
  x: rect.w <= frame.box.w ? 0.5 : between(frame.box.w / 2 / rect.w, (frame.box.w / 2 - rect.x) / rect.w, 1 - frame.box.w / 2 / rect.w),
  y: rect.h <= frame.box.h ? 0.5 : between(frame.box.h / 2 / rect.h, (frame.box.h / 2 - rect.y) / rect.h, 1 - frame.box.h / 2 / rect.h),
});

/** Larger or smaller around a place of the box: what lies under the fingers stays under them. */
export function zoomAt(frame: Frame, view: View, at: Point, factor: number): View {
  const zoom = between(1, view.zoom * factor, mostZoom(frame));
  const spot = toMonitor(placeOf(frame, view), at);
  const scale = scaleOf(frame, zoom);
  const [w, h] = [frame.monitor.w * scale, frame.monitor.h * scale];
  return centred(frame, { zoom }, { x: at.x - spot.x * w, y: at.y - spot.y * h, w, h });
}

export function panBy(frame: Frame, view: View, dx: number, dy: number): View {
  const rect = placeOf(frame, view);
  return centred(frame, view, { ...rect, x: rect.x + dx, y: rect.y + dy });
}

/** The view with this place of the monitor in the middle, as far as its edges allow. */
export function lookAt(frame: Frame, view: View, spot: Point): View {
  const { w, h } = placeOf(frame, view);
  return centred(frame, view, { x: frame.box.w / 2 - spot.x * w, y: frame.box.h / 2 - spot.y * h, w, h });
}

/** Moves the view so far that the pointer is not at its edge. `edge`: a part of the box. */
export function follow(frame: Frame, view: View, pointer: Point, edge = EDGE): View {
  const rect = placeOf(frame, view);
  const at = toBox(rect, pointer);
  const shift = (place: number, box: number) => between(box * edge, place, box * (1 - edge)) - place;
  const [dx, dy] = [shift(at.x, frame.box.w), shift(at.y, frame.box.h)];
  return dx || dy ? panBy(frame, view, dx, dy) : view;
}

/** The zoom at which text of the PC is as large as text of the app: one pixel of the monitor is one of CSS. */
export const readable = (frame: Frame): number => between(1, 1 / whole(frame), mostZoom(frame));

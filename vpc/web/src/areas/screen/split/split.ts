import type { Size } from '../types/view.ts';

/** The edge between picture and mouse area (ui-screen.md 2), as figures: the part of the free room that the mouse area takes, 0 when it is closed. */
export const LEAST = 0.15;
export const MOST = 0.8;
const SIDEWAYS = 0.3;
const STOPS = [0.25, 0.5, 0.75];
const SNAP_PX = 12;
export const STEP = 0.05;

/**
 * The default. Upright the edge lies right below the whole picture at full width, so that no empty strip is left; a monitor that stands on its end is
 * too high for that. `free`: the room of both together. `frame`: what the picture has around it in each direction, in px.
 */
export function usualPart(sideways: boolean, free: Size, monitor: Size, frame: number): number {
  if (sideways) return SIDEWAYS;
  const picture = ((free.w - frame) * monitor.h) / monitor.w + frame;
  return Math.min(MOST, Math.max(LEAST, 1 - picture / Math.max(1, free.h)));
}

/** `px`: how large the area would be with the edge under the finger. */
export function partAt(px: number, free: number): number {
  const part = px / Math.max(1, free);
  if (part < LEAST) return 0;
  return STOPS.find((stop) => Math.abs(px - stop * free) <= SNAP_PX) ?? Math.min(MOST, part);
}

/** One press of an arrow key. From closed it opens at the least, and below the least it closes. */
export function stepped(part: number, larger: boolean): number {
  if (!part) return larger ? LEAST : 0;
  const next = Math.round((part + (larger ? STEP : -STEP)) * 100) / 100;
  return next < LEAST ? 0 : Math.min(MOST, next);
}

/**
 * With the phone's keyboard open the picture keeps its size and the area takes what is left, but not less than the least. `before` and `now`: the
 * free room without the keyboard and with it.
 */
export function besideKeyboard(part: number, before: number, now: number): number {
  if (!part || !before) return part;
  return Math.min(MOST, Math.max(LEAST, 1 - ((1 - part) * before) / Math.max(1, now)));
}

export const PANEL = { least: 240, most: 480, usual: 312, step: 24 };
export const panelAt = (px: number): number => Math.min(PANEL.most, Math.max(PANEL.least, Math.round(px)));

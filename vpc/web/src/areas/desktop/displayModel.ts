import type { Mode, Monitor } from './types.ts';

/** One monitor as he is arranging it; what `display.apply` takes. */
export type Item = {
  connector: string; mode: string; x: number; y: number; scale: number; transform: number; primary: boolean; enabled: boolean;
  mirror_of?: string;
};
type Box = { x: number; y: number; w: number; h: number };

export const draftOf = (monitors: Monitor[]): Item[] => monitors.map((m) => ({
  connector: m.connector, mode: m.mode ?? m.modes[0]?.id ?? '', x: m.x, y: m.y, scale: m.scale, transform: m.transform,
  primary: m.primary, enabled: m.enabled, ...(m.mirror_of ? { mirror_of: m.mirror_of } : {}),
}));

/** What a monitor is called beside the others: two of one name are told apart by their connector. */
export const nameOf = (monitor: Monitor, monitors: Monitor[]): string => (monitors.some((one) => one.connector !== monitor.connector && one.name === monitor.name)
  ? `${monitor.name} (${monitor.connector})` : monitor.name);

export const modeOf = (item: Item, monitors: Monitor[]): Mode | undefined =>
  monitors.find((m) => m.connector === item.connector)?.modes.find((mode) => mode.id === item.mode);

/** Its size on the desk: in logical pixels where the desk counts so (`layout_mode` 1), turned when it stands upright. */
export function sizeOf(item: Item, monitors: Monitor[], layoutMode: number): { w: number; h: number } {
  const mode = modeOf(item, monitors);
  const turned = item.transform % 2 === 1;
  const [w, h] = mode ? (turned ? [mode.h, mode.w] : [mode.w, mode.h]) : [1920, 1080];
  return layoutMode === 2 ? { w, h } : { w: Math.round(w / item.scale), h: Math.round(h / item.scale) };
}

const overlap = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
const near = (value: number, edge: number, span: number) => (Math.abs(value - edge) < span / 8 ? edge : value);
const within = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

/** The place next to one of `placed` that is closest to where it was dropped, and that covers none of them. */
function snap(dropped: Box, placed: Box[]): { x: number; y: number } {
  const found: Box[] = placed.flatMap((r) => {
    let y = within(near(dropped.y, r.y, dropped.h), r.y - dropped.h + 1, r.y + r.h - 1);
    y = near(y, r.y + r.h - dropped.h, dropped.h);
    let x = within(near(dropped.x, r.x, dropped.w), r.x - dropped.w + 1, r.x + r.w - 1);
    x = near(x, r.x + r.w - dropped.w, dropped.w);
    return [
      { ...dropped, x: r.x + r.w, y }, { ...dropped, x: r.x - dropped.w, y },
      { ...dropped, x, y: r.y + r.h }, { ...dropped, x, y: r.y - dropped.h },
    ];
  }).filter((box) => !placed.some((r) => overlap(box, r)));
  const far = (box: Box) => (box.x - dropped.x) ** 2 + (box.y - dropped.y) ** 2;
  return found.sort((a, b) => far(a) - far(b))[0] ?? dropped;
}

/** Every monitor that is on touches another one, none covers another, and the desk begins at 0, 0. */
export function settle(items: Item[], monitors: Monitor[], layoutMode: number, first?: string): Item[] {
  const own = items.filter((item) => item.enabled && !item.mirror_of);
  const start = own.find((item) => item.connector === first) ?? own.find((item) => item.primary) ?? own[0];
  if (!start) return items;
  const places = new Map([[start.connector, { x: start.x, y: start.y, ...sizeOf(start, monitors, layoutMode) }]]);
  const rest = own.filter((item) => item !== start)
    .sort((a, b) => (a.x - start.x) ** 2 + (a.y - start.y) ** 2 - ((b.x - start.x) ** 2 + (b.y - start.y) ** 2));
  for (const item of rest) {
    const size = sizeOf(item, monitors, layoutMode);
    places.set(item.connector, { ...size, ...snap({ x: item.x, y: item.y, ...size }, [...places.values()]) });
  }
  const left = Math.min(...[...places.values()].map((p) => p.x));
  const top = Math.min(...[...places.values()].map((p) => p.y));
  return items.map((item) => {
    const place = places.get(item.mirror_of ?? item.connector);
    return place && item.enabled ? { ...item, x: place.x - left, y: place.y - top } : item;
  });
}

/** He dropped a monitor at (x, y): it snaps to the others, which stay. */
export function moveTo(items: Item[], connector: string, x: number, y: number, monitors: Monitor[], layoutMode: number): Item[] {
  const moved = items.map((item) => (item.connector === connector ? { ...item, x: Math.round(x), y: Math.round(y) } : item));
  const anchor = moved.find((item) => item.enabled && !item.mirror_of && item.connector !== connector);
  return settle(moved, monitors, layoutMode, anchor?.connector);
}

export type Side = 'left' | 'right' | 'above' | 'below';

/** The same without dragging: next to another monitor. */
export function moveBeside(items: Item[], connector: string, side: Side, other: string, monitors: Monitor[], layoutMode: number): Item[] {
  const item = items.find((one) => one.connector === connector)!;
  const target = items.find((one) => one.connector === other)!;
  const own = sizeOf(item, monitors, layoutMode);
  const theirs = sizeOf(target, monitors, layoutMode);
  const at = {
    left: [target.x - own.w, target.y], right: [target.x + theirs.w, target.y],
    above: [target.x, target.y - own.h], below: [target.x, target.y + theirs.h],
  }[side];
  const moved = items.map((one) => (one.connector === connector ? { ...one, x: at[0], y: at[1] } : one));
  return settle(moved, monitors, layoutMode, other);
}

const closest = <T>(all: T[], away: (one: T) => number): T => all.reduce((best, one) => (away(one) < away(best) ? one : best), all[0]);
export const nearest = (scales: number[], wanted: number): number => closest(scales, (scale) => Math.abs(scale - wanted));

/** The mode of that size whose rate is the closest to the present one; none when this monitor has no such size. */
export function modeFor(item: Item, size: { w: number; h: number } | undefined, monitors: Monitor[]): Mode | undefined {
  const fitting = (monitors.find((m) => m.connector === item.connector)?.modes ?? []).filter((m) => m.w === size?.w && m.h === size?.h);
  const hz = modeOf(item, monitors)?.hz ?? 60;
  return closest(fitting, (mode) => Math.abs(mode.hz - hz));
}

/** The scales to choose from. With `oneScale` (X11) all monitors have the same one, so only what each of them can show. */
export function scalesOf(item: Item, items: Item[], monitors: Monitor[], oneScale: boolean): number[] {
  const own = modeOf(item, monitors)?.scales ?? [1];
  if (!oneScale) return own;
  const others = items.filter((one) => one.connector !== item.connector && one.enabled && !one.mirror_of).map((one) => modeOf(one, monitors)?.scales ?? []);
  const common = own.filter((scale) => others.every((scales) => scales.some((one) => Math.abs(one - scale) < 0.005)));
  return common.length ? common : own;
}

/** A change to one monitor, with what follows from it: one main monitor among those on, mirrors that still can, and places that fit. */
export function change(items: Item[], connector: string, patch: Partial<Item>, monitors: Monitor[], layoutMode: number, oneScale = false): Item[] {
  let next = items.map((item) => {
    if (item.connector === connector) return { ...item, ...patch };
    if (patch.primary) return { ...item, primary: false };
    return item;
  }).map((item) => ('mirror_of' in item && !item.mirror_of ? { ...item, mirror_of: undefined } : item));
  const on = next.filter((item) => item.enabled && !item.mirror_of);
  const main = on.find((item) => item.primary) ?? on[0];
  next = next.map((item) => {
    const source = on.find((one) => one.connector === item.mirror_of);
    const mode = source && modeFor(item, modeOf(source, monitors), monitors);       // a mirror goes along with the size of what it shows
    return { ...item, ...(mode ? { mode: mode.id } : item.mirror_of ? { mirror_of: undefined } : {}), primary: item.connector === main?.connector };
  });
  const leads = next.find((item) => item.connector === (patch.scale ? connector : main?.connector));
  if (oneScale && leads) {
    const scale = nearest(scalesOf(leads, next, monitors, true), leads.scale);
    next = next.map((item) => (item.enabled ? { ...item, scale } : item));
  }
  return settle(next, monitors, layoutMode);
}

/** A mirror shows the same: it takes the mode of the same size. */
export function mirror(items: Item[], connector: string, target: string | undefined, monitors: Monitor[], layoutMode: number, oneScale = false): Item[] {
  const item = items.find((one) => one.connector === connector)!;
  const shown = items.find((one) => one.connector === target);
  const mode = shown && modeFor(item, modeOf(shown, monitors), monitors);
  return change(items, connector, mode ? { mirror_of: target, mode: mode.id, primary: false } : { mirror_of: undefined }, monitors, layoutMode, oneScale);
}

export const toLayout = (items: Item[]): string => JSON.stringify(items.map((item) => {
  const { mirror_of, ...rest } = item;
  return mirror_of ? { ...rest, mirror_of } : rest;
}));

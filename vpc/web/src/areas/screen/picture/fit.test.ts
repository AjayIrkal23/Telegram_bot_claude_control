import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import * as fit from './fit.ts';
import { thrift } from './network.ts';
import { rateFor, RateTeller, SMALL } from './rate.ts';

const phone: fit.Frame = { box: { w: 384, h: 300 }, monitor: { w: 1920, h: 1080 }, dpr: 3 };

test('the whole picture stands in the middle, never cut off', () => {
  expect(fit.placeOf(phone, fit.WHOLE)).toEqual({ x: 0, y: 42, w: 384, h: 216 });
  const high = fit.placeOf({ ...phone, box: { w: 800, h: 180 } }, fit.WHOLE);
  expect(high).toEqual({ x: 240, y: 0, w: 320, h: 180 });
});

test('what lies under the fingers stays under them, and the picture never leaves its box', () => {
  const at = { x: 100, y: 100 };
  const before = fit.toMonitor(fit.placeOf(phone, fit.WHOLE), at);
  const view = fit.zoomAt(phone, fit.WHOLE, at, 3);
  const after = fit.toMonitor(fit.placeOf(phone, view), at);
  expect(after.x).toBeCloseTo(before.x, 2);
  expect(after.y).toBeCloseTo(before.y, 2);
  const pushed = fit.placeOf(phone, fit.panBy(phone, view, 5000, -5000));
  expect(pushed.x).toBeCloseTo(0);
  expect(pushed.y + pushed.h).toBeCloseTo(300, 0);
  expect(fit.zoomAt(phone, view, at, 0.01).zoom).toBe(1);
  expect(fit.placeOf(phone, { ...view, zoom: 99 }).w).toBeCloseTo(1920 * 3);
});

test('near one pixel for one pixel it is exactly that, and on whole pixels of the display', () => {
  const desk: fit.Frame = { box: { w: 1950, h: 1100 }, monitor: { w: 1920, h: 1080 }, dpr: 1 };
  expect(fit.placeOf(desk, fit.WHOLE)).toEqual({ x: 15, y: 10, w: 1920, h: 1080 });
  expect(fit.scaleOf(phone, 1 / 3 / 0.2 * 1.01)).toBe(1 / 3);
  const { x, y } = fit.placeOf({ ...phone, box: { w: 383, h: 301 } }, fit.WHOLE);
  expect((x * 3) % 1).toBeCloseTo(0);
  expect((y * 3) % 1).toBeCloseTo(0);
  // A picture that is a little larger than the box is not made exact, because then it would be cut off.
  expect(fit.placeOf({ ...desk, box: { w: 1900, h: 1100 } }, fit.WHOLE).w).toBe(1900);
});

test('the view follows a pointer that comes near its edge, and stays while it is in the middle', () => {
  const view = fit.zoomAt(phone, fit.WHOLE, { x: 192, y: 150 }, 4);
  expect(fit.follow(phone, view, { x: 0.5, y: 0.5 })).toBe(view);
  const right = fit.follow(phone, view, { x: 0.8, y: 0.5 });
  expect(right.x).toBeGreaterThan(view.x);
  expect(fit.toBox(fit.placeOf(phone, right), { x: 0.8, y: 0.5 }).x).toBeCloseTo(384 * 0.82, 0);
  expect(fit.placeOf(phone, fit.follow(phone, view, { x: 1, y: 1 })).x).toBeCloseTo(384 - fit.placeOf(phone, view).w, 0);
});

test('the PC sends the size of contracts 14.2, and every pixel as soon as he looks closer', () => {
  expect(rateFor('auto', true, 1920, 1152)).toEqual({ maxw: 1280, fps: 30, kbit: 1500 });
  expect(rateFor('auto', false, 1920, 900)).toEqual({ maxw: 1920, fps: 30, kbit: 4000 });
  expect(rateFor('auto', true, 1920, 2300)).toEqual({ maxw: 1920, fps: 30, kbit: 3400 });
  expect(rateFor('auto', false, 3840, 3000).maxw).toBe(3840);
  expect(rateFor('auto', true, 1024, 2300).maxw).toBe(1024);
  expect(rateFor('sharp', true, 1920, 100).maxw).toBe(1920);
  expect(rateFor('smooth', false, 1920, 1900).maxw).toBe(1280);
  expect(SMALL).toEqual({ maxw: 640, fps: 10, kbit: 500 });
  expect(rateFor('auto', true, 3840, 3000)).toEqual({ maxw: 3840, fps: 30, kbit: 4000 });      // never more than Sharp text on a phone
});

test('over mobile data it stays at 1.5 Mbit/s: every pixel, but half as many pictures; what he chooses himself counts', () => {
  const rate = (quality: 'auto' | 'sharp', phone: boolean, monitor: number, shown: number) => rateFor(quality, phone, monitor, shown, true);
  expect(rate('auto', true, 1920, 1152)).toEqual({ maxw: 1280, fps: 30, kbit: 1500 });
  expect(rate('auto', true, 1920, 2300)).toEqual({ maxw: 1920, fps: 15, kbit: 1500 });
  expect(rate('auto', true, 3840, 3000)).toEqual({ maxw: 3840, fps: 15, kbit: 2000 });
  expect(rate('auto', false, 1920, 1900)).toEqual({ maxw: 1920, fps: 15, kbit: 1500 });         // a computer that saves data
  expect(rate('sharp', true, 1920, 2300)).toEqual({ maxw: 1920, fps: 15, kbit: 4000 });
});

test('a phone counts as being on mobile data until it says that it is on Wi-Fi', () => {
  const on = (connection: object | undefined, phone = true) => { vi.stubGlobal('navigator', { connection }); return thrift(phone); };
  expect([on({ type: 'wifi' }), on({ type: 'ethernet' }), on({ type: 'cellular' }), on({ type: 'unknown' }), on(undefined)]).toEqual([null, null, 'mobile', 'unknown', 'unknown']);
  expect([on({ type: 'wifi', saveData: true }), on({ saveData: true }, false)]).toEqual(['saving', 'saving']);
  expect([on(undefined, false), on({ effectiveType: '4g' }, false), on({ type: 'cellular' }, false)]).toEqual([null, null, 'mobile']);
  vi.unstubAllGlobals();
});

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

test('one word to the PC when everything has come to rest, and none for what it knows', () => {
  let shown = 1000;
  const told: number[] = [];
  const teller = new RateTeller(() => rateFor('auto', true, 1920, shown), ({ maxw }) => told.push(maxw));
  teller.first();
  for (let i = 0; i < 20; i += 1) { shown += 100; teller.changed(); vi.advanceTimersByTime(50); }
  expect(told).toEqual([]);
  vi.advanceTimersByTime(200);
  expect(told).toEqual([1920]);
  teller.changed();
  vi.advanceTimersByTime(500);
  expect(told).toEqual([1920]);
  teller.busy(true);                                                        // the edge is dragged
  shown = 900;
  for (let i = 0; i < 20; i += 1) { teller.changed(); vi.advanceTimersByTime(300); }
  expect(told).toEqual([1920]);
  teller.busy(false);
  vi.advanceTimersByTime(190);
  expect(told).toEqual([1920]);
  vi.advanceTimersByTime(20);
  expect(told).toEqual([1920, 1280]);
});

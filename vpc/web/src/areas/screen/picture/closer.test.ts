import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { be, finger, point } from '../testing/fakes.ts';
import { table } from '../testing/table.ts';

/** More room than the whole monitor needs: the picture comes closer, follows the pointer and shows a small map (ui-screen.md 2). */
let t: ReturnType<typeof table>;
beforeEach(() => { vi.useFakeTimers(); be('phone'); t = table(); });
afterEach(() => { t.stop(); vi.unstubAllGlobals(); be('computer'); });
const wait = (ms: number) => vi.advanceTimersByTime(ms);
const WIDE = 384;                                                           // the whole monitor is 216 px high at this width
/** His finger moves the pointer there. */
const to = (x: number, y: number) => {
  t.hands.gestures.start(1, 0, 0, performance.now());
  t.hands.pointer.to({ x, y });
  t.hands.gestures.end(1, performance.now());
  wait(900);
};
const inBox = () => t.surface.pointerInBox();
const expectInSight = () => {
  const { w, h } = t.surface.frame.box;
  expect(inBox().x).toBeGreaterThanOrEqual(-0.5);
  expect(inBox().x).toBeLessThanOrEqual(w + 0.5);
  expect(inBox().y).toBeGreaterThanOrEqual(-0.5);
  expect(inBox().y).toBeLessThanOrEqual(h + 0.5);
};

test.each([[0.5, 0.5], [0.95, 0.1], [0.02, 0.9]])('between whole and closer there is no jump, in both directions, with the pointer at %f, %f', (x, y) => {
  vi.stubGlobal('devicePixelRatio', 3);
  t.room(WIDE, 150);
  t.surface.closer('y');
  t.hands.pointer.to({ x, y });
  wait(1000);
  let before = { w: t.surface.rect.w, ...inBox() };
  const heights = Array.from({ length: 400 }, (_, i) => 150 + i);
  for (const h of [...heights, ...heights.toReversed()]) {
    t.room(WIDE, h);                                                        // one pixel of the edge at a time, also over 1 pixel for 1 pixel
    const { rect } = t.surface;
    if (h <= 216) expect(rect.w).toBeLessThanOrEqual(WIDE);                 // the whole monitor
    else expect(Math.abs(rect.h - h), `at ${h}`).toBeLessThanOrEqual(0.4);  // and no empty bar from there on
    expect(Math.abs(rect.w - before.w), `at ${h}`).toBeLessThan(2.3);       // 16:9 of a pixel, and the rounding
    expect(Math.hypot(inBox().x - before.x, inBox().y - before.y), `at ${h}`).toBeLessThan(3);
    before = { w: rect.w, ...inBox() };
  }
});

test('sideways the width counts, not the height', () => {
  t.room(300, 300);
  t.surface.closer('x');
  expect(t.surface.rect.w).toBeCloseTo(300, 0);                             // narrow: whole, with bars above and below
  t.room(700, 300);
  expect(t.surface.rect.w).toBeCloseTo(700, 0);                             // 533 px would be the whole monitor
  expect(t.surface.rect.h).toBeGreaterThan(300);
  t.room(533, 300);
  expect(t.surface.rect.h).toBeCloseTo(300, 0);
});

test('the pointer reaches every corner of the monitor and is never out of sight on the way', () => {
  t.room(WIDE, 400);
  t.surface.closer('y');
  wait(1000);
  for (const [x, y] of [[0, 0], [1, 0], [1, 1], [0, 1], [1, 0], [0, 1]]) {
    const hand = finger(t.area, 1, 200, 500);
    for (let i = 0; i < 40; i += 1) { hand.by(x ? 12 : -12, y ? 12 : -12); expectInSight(); }
    hand.up();
    wait(1000);
    expect(t.hands.pointer.at).toEqual({ x, y });
    expect(t.surface.rect.x).toBeCloseTo(x ? WIDE - t.surface.rect.w : 0, 0);        // the edge of the monitor at the edge of the box
    expectInSight();
  }
});

test('it also goes to where the PC says that the pointer is, but not under a real mouse, nor under a finger that touches the place itself', () => {
  t.room(WIDE, 400);
  t.surface.closer('y');
  t.hands.pointer.told({ x: 0.97, y: 0.04 });
  wait(1000);
  expectInSight();
  t.stop();
  t = table();
  t.surface.toggleZoom();
  wait(1000);
  const { x } = t.surface.rect;
  point(t.box, 'pointermove', 400, 170, { mouse: true, buttons: 0 });
  wait(1000);
  expect(t.surface.rect.x).toBe(x);
  t.state.mode = 'touch';
  finger(t.box, 1, 300, 170).up();
  wait(100);
  finger(t.box, 1, 300, 170).by(105, 0).up();
  wait(1000);
  expect(t.surface.rect.x).toBe(x);
});

test('the view follows softly, and at once for somebody who wants no movement', () => {
  t.room(WIDE, 400);
  t.surface.closer('y');
  wait(1000);
  const from = t.surface.rect.x;
  t.hands.gestures.start(1, 0, 0, performance.now());
  t.hands.pointer.to({ x: 0.72, y: 0.5 });
  const seen = [t.surface.rect.x];
  for (let i = 0; i < 60; i += 1) { wait(16); seen.push(t.surface.rect.x); }
  expect(from - seen[0]).toBeLessThan(2);
  expect(seen.at(-1)).toBeCloseTo(from + 0.82 * WIDE - (0.72 * t.surface.rect.w + from), 0);
  expect(seen.every((x, i) => i === 0 || (x <= seen[i - 1] && seen[i - 1] - x < 8))).toBe(true);
  vi.stubGlobal('matchMedia', () => ({ matches: true }));
  t.hands.pointer.to({ x: 0.2, y: 0.5 });
  const at = t.surface.rect.x;
  wait(1000);
  expect(t.surface.rect.x).toBe(at);
});

test('the map shows the part on view, leaves the corner of the pointer, and goes after two seconds without a movement', () => {
  t.room(WIDE, 200);
  t.surface.closer('y');
  expect(t.map.dataset.shown).toBe('false');                                // the whole monitor is there
  t.room(WIDE, 216.2);                                                      // and at the default place too, whatever the display rounds
  expect([t.map.dataset.shown, t.surface.view.zoom]).toEqual(['false', 1]);
  t.room(WIDE, 432);                                                       // twice as large
  expect(t.map.dataset).toMatchObject({ shown: 'true', side: 'right' });
  expect([parseFloat(t.part.style.left), parseFloat(t.part.style.width), parseFloat(t.part.style.height)]).toEqual([25, 50, 100]);
  to(0.98, 0.05);
  expect(t.map.dataset.side).toBe('right');                                 // it stands below, far from there
  expect(parseFloat(t.part.style.left)).toBeCloseTo(50, 0);
  to(0.98, 0.95);
  expect(t.map.dataset.side).toBe('left');
  to(0.98, 0.1);
  expect(t.map.dataset.side).toBe('left');                                  // it does not run to and fro
  to(0.02, 0.95);
  expect(t.map.dataset.side).toBe('right');
  wait(1000);
  expect(t.map.dataset.shown).toBe('true');
  wait(1100);
  expect(t.map.dataset.shown).toBe('false');
  to(0.03, 0.95);
  expect(t.map.dataset.shown).toBe('true');
});

test('a map at the upper edge leaves the upper corners, and in a narrow box it stays calm under a pointer in the middle', () => {
  t.state.low = false;
  t.room(WIDE, 432);
  t.surface.closer('y');
  to(0.98, 0.95);
  expect(t.map.dataset.side).toBe('right');
  to(0.98, 0.05);
  expect(t.map.dataset.side).toBe('left');
  t.room(170, 432);
  const sides = Array.from({ length: 12 }, (_, i) => { to(i % 2 ? 0.5 : 0.505, 0.05); return t.map.dataset.side; });
  expect(new Set(sides.slice(1)).size).toBe(1);
});

test('the map shows the last picture of a screen that stands still, and draws at most four a second', () => {
  const drawn = vi.fn();
  HTMLCanvasElement.prototype.getContext = (() => ({ drawImage: drawn })) as never;
  t.stop();
  t = table();
  HTMLCanvasElement.prototype.getContext = () => null;
  t.canvas.width = 0;
  t.room(WIDE, 400);
  t.surface.closer('y');                                                    // the map is there before the first picture
  expect(drawn).not.toHaveBeenCalled();
  t.canvas.width = 1280;
  for (let i = 0; i < 30; i += 1) { t.miniMap.painted(); wait(33); }
  expect(drawn.mock.calls.length).toBeGreaterThanOrEqual(3);
  expect(drawn.mock.calls.length).toBeLessThanOrEqual(5);
  drawn.mockClear();
  t.miniMap.painted();
  wait(300);
  expect(drawn).toHaveBeenCalledTimes(1);
  expect(drawn.mock.calls[0][0]).toBe(t.canvas);
});

test('a tap or a drag on the map moves the view and nothing at the PC; the next movement of the pointer brings it back', () => {
  t.room(WIDE, 432);
  t.surface.closer('y');
  wait(500);
  const left = 10 + WIDE - 12 - 120;
  point(t.map, 'pointerdown', left + 118, 60);
  wait(800);
  expect(t.surface.rect.x).toBeCloseTo(WIDE - t.surface.rect.w, 0);
  point(t.map, 'pointermove', left + 30, 60);
  wait(5000);
  expect(t.map.dataset.shown).toBe('true');                                 // the finger is still there
  expect(-t.surface.rect.x / t.surface.rect.w).toBeCloseTo(0, 1);
  point(t.map, 'pointerup', left + 30, 60);
  expect(t.sent).toEqual([]);
  point(t.map, 'pointerdown', left + 118, 60);
  point(t.map, 'pointerup', left + 118, 60);
  t.hands.pointer.told({ x: 0.05, y: 0.5 });
  wait(1000);
  expect(inBox().x).toBeLessThan(0);                                        // moved at the PC: the view that he chose stays
  finger(t.area, 1, 200, 500).by(20, 0).up();
  expectInSight();
});

test('a pinch wins, also while the box changes, until the edge is moved again', () => {
  t.room(WIDE, 400);
  t.surface.closer('y');
  wait(500);
  const [a, b] = [finger(t.box, 1, 180, 170), finger(t.box, 2, 240, 170)];
  for (let i = 0; i < 10; i += 1) { a.by(-5, 0); b.by(5, 0); }
  a.up(); b.up();
  const pinched = t.surface.view.zoom;
  expect(t.surface.rect.h).toBeGreaterThan(800);
  t.room(WIDE, 380);
  expect(t.surface.view.zoom).toBe(pinched);
  t.surface.refill();
  expect(t.surface.rect.h).toBeGreaterThan(700);                            // softly here too
  wait(1000);
  expect(t.surface.rect.h).toBeCloseTo(380, 0);
});

test('whole again: softly back, and the map goes', () => {
  t.room(WIDE, 400);
  t.surface.closer('y');
  wait(1000);
  t.surface.closer(null);
  expect(t.surface.rect.w).toBeGreaterThan(WIDE + 50);
  wait(1000);
  expect(t.surface.rect.w).toBeCloseTo(WIDE, 0);
  expect(t.map.dataset.shown).toBe('false');
  t.room(WIDE, 450);
  expect(t.surface.rect.w).toBeCloseTo(WIDE, 0);
});

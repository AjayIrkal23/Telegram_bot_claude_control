import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { be, finger, point } from '../testing/fakes.ts';
import { table } from '../testing/table.ts';

/** Every row of the table in ui-screen.md 2, from the events of the page to what the PC gets. */
let t: ReturnType<typeof table>;
beforeEach(() => { vi.useFakeTimers(); be('phone'); });
afterEach(() => { t.stop(); be('computer'); });
const wait = (ms: number) => vi.advanceTimersByTime(ms);

test('trackpad: one finger moves the pointer, on the picture and on the mouse area, and nothing is clicked', () => {
  t = table();
  finger(t.area, 1, 200, 400).by(60, 0).up();
  wait(600);
  expect(t.last.x).toBeGreaterThan(0.55);
  expect(t.last.y).toBeCloseTo(0.5);
  const before = t.last.x;
  finger(t.box, 1, 200, 100).by(-40, 20).up();
  wait(600);
  expect(t.last.x).toBeLessThan(before);
  expect(t.last.y).toBeGreaterThan(0.5);
  expect(t.acts).toEqual([]);
});

test('trackpad: a quick finger takes the pointer further than a slow one over the same way', () => {
  t = table();
  const slow = finger(t.area, 1, 100, 400);
  for (let i = 0; i < 48; i += 1) { wait(30); slow.by(1, 0); }
  slow.up();
  wait(300);
  const way = t.last.x - 0.5;
  t.stop();
  t = table();
  const quick = finger(t.area, 1, 100, 400);
  for (let i = 0; i < 3; i += 1) { wait(8); point(t.area, 'pointermove', 116 + i * 16, 400); }
  quick.up();
  wait(300);
  expect(t.last.x - 0.5).toBeGreaterThan(way * 1.3);
});

test('the pointer is drawn in the same event, and at most one place goes in 8 ms, the newest one last', () => {
  t = table();
  finger(t.area, 1, 100, 400).by(12, 0);
  t.sent.length = 0;
  const seen = new Set<string>();
  for (let i = 0; i < 6; i += 1) { wait(2); point(t.area, 'pointermove', 116 + i * 3, 400); seen.add(t.mark.style.transform); }
  expect(seen.size).toBe(6);
  expect(t.mark.hidden).toBe(false);
  expect(t.sent.length).toBeLessThanOrEqual(2);
  wait(20);
  expect(t.last.x).toBeCloseTo(t.hands.pointer.at.x);
});

test('trackpad: a tap clicks where the pointer is, and its place goes first', () => {
  t = table();
  finger(t.area, 1, 200, 400).up();
  expect(t.sent.map(({ t: kind }) => kind)).toEqual(['mv', 'btn']);         // pressed at once
  expect(t.sent[0]).toMatchObject({ x: 0.5, y: 0.5, sure: true });
  wait(260);
  expect(t.acts).toEqual(['down 0', 'up 0']);
});

test('two taps are a double click', () => {
  t = table();
  finger(t.area, 1, 200, 400).up();
  wait(100);
  finger(t.area, 1, 203, 402).up();
  wait(300);
  expect(t.acts).toEqual(['down 0', 'up 0', 'down 0', 'up 0']);
});

test('tap, then hold and move drags: the button goes down once and stays down until the finger is up', () => {
  t = table();
  finger(t.area, 1, 200, 400).up();
  wait(120);
  const second = finger(t.area, 1, 200, 400);
  wait(700);                                                                // holding still is no right click here
  second.by(50, 0);
  expect(t.acts).toEqual(['down 0']);
  expect(t.last.x).toBeGreaterThan(0.55);
  second.up();
  expect(t.acts).toEqual(['down 0', 'up 0']);
  wait(1000);
  expect(t.acts).toEqual(['down 0', 'up 0']);
});

test('half a second still is a right click; moving afterwards does nothing', () => {
  t = table();
  const one = finger(t.area, 1, 200, 400);
  one.by(3, 3);                                                             // a hand trembles
  wait(520);
  expect(t.acts).toEqual(['down 2', 'up 2']);
  const at = t.last;
  one.by(60, 0).up();
  wait(300);
  expect(t.acts).toEqual(['down 2', 'up 2']);
  expect(t.last).toEqual(at);
});

test('two fingers tap for a right click, three for a middle click', () => {
  t = table();
  const [a, b] = [finger(t.area, 1, 180, 400), finger(t.area, 2, 240, 400)];
  wait(60);
  a.up(); b.up();
  expect(t.acts).toEqual(['down 2', 'up 2']);
  wait(400);
  const three = [1, 2, 3].map((id) => finger(t.area, id, 120 + id * 60, 400));
  wait(60);
  three.forEach((one) => one.by(1, 1));
  three.forEach((one) => one.up());
  wait(400);
  expect(t.acts.slice(2)).toEqual(['down 1', 'up 1']);
});

test('trackpad: two fingers scroll the way the fingers go, and the pointer stays', () => {
  t = table();
  const [a, b] = [finger(t.area, 1, 180, 500), finger(t.area, 2, 240, 500)];
  for (let i = 0; i < 10; i += 1) { a.by(0, -8); b.by(0, -8); }
  a.up(); b.by(0, -30).up();
  wait(300);
  expect(t.wheel().dy).toBeGreaterThan(100);                                // positive is down: the page goes up with the fingers
  expect(Math.abs(t.wheel().dx)).toBeLessThan(10);
  expect(t.sent.filter(({ t: kind }) => kind === 'mv')).toEqual([]);
  expect(t.acts.every((act) => act === 'wheel')).toBe(true);
});

test('a pinch only changes the view and is never sent', () => {
  t = table();
  const [a, b] = [finger(t.box, 1, 180, 170), finger(t.box, 2, 240, 170)];
  for (let i = 0; i < 10; i += 1) { a.by(-5, 0); b.by(5, 0); }
  a.up(); b.up();
  wait(400);
  expect(t.surface.view.zoom).toBeGreaterThan(2);
  expect(t.sent).toEqual([]);
});

test('zoomed in, the view follows the pointer to the edge of the picture', () => {
  t = table();
  t.surface.zoom({ x: 200, y: 150 }, 4);
  const from = t.surface.rect.x;
  finger(t.area, 1, 100, 400).by(200, 0).up();
  expect(t.surface.rect.x).toBeLessThan(from);
  expect(t.surface.pointerInBox().x).toBeLessThanOrEqual(400 * 0.96 + 1);   // in sight at once,
  wait(1000);
  const { x } = t.surface.pointerInBox();
  expect(x).toBeGreaterThan(0);
  expect(x).toBeLessThanOrEqual(400 * 0.82 + 1);                            // and soon away from the edge
});

test('touch: a tap clicks where the finger is', () => {
  t = table('touch');
  finger(t.box, 1, 110, 113.75).up();                                       // a quarter of the picture from its left and top
  wait(260);
  expect(t.acts).toEqual(['down 0', 'up 0']);
  expect(t.last.x).toBeCloseTo(0.25);
  expect(t.last.y).toBeCloseTo(0.25);
});

test('touch: one finger scrolls there, tap and move drags there, two fingers move the view', () => {
  t = table('touch');
  finger(t.box, 1, 110, 170).by(0, -60).up();
  expect(t.wheel().dy).toBeGreaterThan(100);
  expect(t.last.x).toBeCloseTo(0.25);
  wait(700);
  t.sent.length = 0;
  finger(t.box, 1, 110, 170).up();
  wait(100);
  finger(t.box, 1, 112, 170).by(98, 0).up();
  expect(t.acts).toEqual(['down 0', 'up 0']);
  expect(t.last.x).toBeCloseTo(0.5);
  wait(700);
  t.sent.length = 0;
  t.surface.zoom({ x: 200, y: 150 }, 3);
  const { x } = t.surface.rect;
  const [a, b] = [finger(t.box, 1, 150, 170), finger(t.box, 2, 210, 170)];
  for (let i = 0; i < 5; i += 1) { a.by(-8, 0); b.by(-8, 0); }
  expect(t.surface.rect.x).toBeLessThan(x - 20);
  expect(t.sent).toEqual([]);
});

test('touch: holding still is a right click at the finger, a double tap hits the same place twice', () => {
  t = table('touch');
  finger(t.box, 1, 310, 170);
  wait(520);
  expect(t.acts).toEqual(['down 2', 'up 2']);
  expect(t.last.x).toBeCloseTo(0.75);
  point(t.box, 'pointerup', 310, 170);
  wait(700);
  finger(t.box, 1, 110, 170).up();
  wait(90);
  finger(t.box, 1, 117, 174).up();                                          // GNOME takes two clicks 5 px apart for one double click
  const places = t.sent.filter(({ t: kind }) => kind === 'mv').slice(-2) as unknown as { x: number }[];
  expect(places[0].x).toBe(places[1].x);
});

test('the drag lock holds the button while fingers come and go; a tap ends it and is no click', () => {
  t = table();
  t.hands.clicks.lock(true);
  finger(t.area, 1, 200, 400).by(40, 0).up();
  wait(400);
  finger(t.area, 1, 200, 400).by(40, 0).up();
  wait(400);
  expect(t.acts).toEqual(['down 0']);
  finger(t.area, 1, 200, 400).up();
  wait(400);
  expect(t.acts).toEqual(['down 0', 'up 0']);
  expect(t.hands.clicks.locked).toBe(false);
});

test('when the phone takes the fingers away, nothing stays down', () => {
  t = table();
  finger(t.area, 1, 200, 400).up();
  finger(t.area, 1, 200, 400).by(40, 0).cancel();
  expect(t.acts).toEqual(['down 0', 'up 0']);
  expect(t.hands.held.any).toBe(false);
});

test('while the PC takes no input, fingers move only the view', () => {
  t = table('look');
  finger(t.box, 1, 200, 170).up();
  wait(300);
  finger(t.box, 1, 200, 170).by(50, 0).up();
  finger(t.box, 1, 200, 170);
  wait(600);
  expect(t.sent).toEqual([]);
});

test('no event of a finger scrolls the page, and none takes the keyboard from the field', () => {
  t = table();
  expect(point(t.area, 'pointerdown', 200, 400).defaultPrevented).toBe(true);
  for (const type of ['touchstart', 'touchmove', 'gesturestart', 'contextmenu', 'mousedown']) {
    const event = new Event(type, { bubbles: true, cancelable: true });
    t.box.dispatchEvent(event);
    expect(event.defaultPrevented, type).toBe(true);
  }
});

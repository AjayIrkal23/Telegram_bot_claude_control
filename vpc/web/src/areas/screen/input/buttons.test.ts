import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { be, finger, point } from '../testing/fakes.ts';
import { table } from '../testing/table.ts';

/** [Left] and [Right] at the foot of the mouse area: real buttons, also together with a finger on the area (ui-screen.md 2). */
let t: ReturnType<typeof table>;
beforeEach(() => { vi.useFakeTimers(); be('phone'); t = table(); });
afterEach(() => { t.stop(); be('computer'); });
const wait = (ms: number) => vi.advanceTimersByTime(ms);
const press = (element: HTMLElement, id = 1) => finger(element, id, 100, 600);

test('down with the finger, up with it, however long that is and wherever it slides; the place goes first', () => {
  const left = press(t.left);
  expect(t.sent.map(({ t: kind }) => kind)).toEqual(['mv', 'btn']);
  wait(3000);
  left.by(200, -300);
  expect(t.acts).toEqual(['down 0']);
  expect(t.left.dataset.down).toBe('true');
  left.up();
  expect(t.acts).toEqual(['down 0', 'up 0']);
  expect(t.left.dataset.down).toBeUndefined();
  press(t.right).up();
  expect(t.acts.slice(2)).toEqual(['down 2', 'up 2']);
});

test('one finger holds [Left] while another moves: a drag, and the last place goes before the button goes up', () => {
  const left = press(t.left);
  const from = t.last.x;
  const hand = finger(t.area, 2, 200, 400).by(60, 0);
  expect(t.last.x).toBeGreaterThan(from);
  expect(t.acts).toEqual(['down 0']);
  point(t.area, 'pointermove', 270, 400, { id: 2 });                        // sooner than the next message may go
  const { at } = t.hands.pointer;
  left.up();
  expect(t.sent.slice(-2)).toEqual([{ t: 'mv', ...at, sure: true }, { t: 'btn', b: 0, down: false }]);
  hand.by(20, 0).up();
  wait(1000);
  expect(t.acts).toEqual(['down 0', 'up 0']);
  expect(t.last.x).toBeGreaterThan(at.x);
});

test('the moving finger may rest, tap and come again: while a button is held it only moves', () => {
  const left = press(t.left);
  const hand = finger(t.area, 2, 200, 400);
  wait(2000);                                                               // else that is the right button, and the finger is dead
  const { x } = t.hands.pointer.at;
  hand.by(40, 0).up();
  expect(t.hands.pointer.at.x).toBeGreaterThan(x);
  finger(t.area, 2, 200, 400).up();
  wait(400);
  const [a, b] = [finger(t.area, 2, 200, 400), finger(t.area, 3, 260, 400)];
  a.up(); b.up();
  wait(400);
  expect(t.acts).toEqual(['down 0']);
  left.up();
  expect(t.acts).toEqual(['down 0', 'up 0']);
  finger(t.area, 2, 200, 400).up();
  wait(300);
  expect(t.acts.slice(2)).toEqual(['down 0', 'up 0']);                      // and a tap clicks again
});

test('two quick taps are a double click at one place, also right after a tap on the area', () => {
  press(t.left).up();
  wait(80);
  press(t.left).up();
  expect(t.acts).toEqual(['down 0', 'up 0', 'down 0', 'up 0']);
  const places = t.sent.filter((message) => message.t === 'mv').map(({ x, y }) => [x, y]);
  expect(new Set(places.map(String)).size).toBe(1);
  t.sent.length = 0;
  finger(t.area, 2, 200, 400).up();
  wait(100);
  const left = press(t.left);                                               // the click of the tap ends here, not in the middle of this press
  expect(t.acts).toEqual(['down 0', 'up 0', 'down 0']);
  wait(1000);
  expect(t.acts).toHaveLength(3);
  left.up();
  expect(t.acts).toHaveLength(4);
});

test('Drag and [Left]: the lock takes over what the finger holds, and a press on [Left] ends the lock', () => {
  const left = press(t.left);
  t.hands.clicks.lock(true);
  left.up();
  expect(t.acts).toEqual(['down 0']);
  press(t.left).up();
  expect(t.acts).toEqual(['down 0', 'up 0']);
  const again = press(t.left);
  t.hands.clicks.lock(true);
  t.hands.clicks.lock(false);                                               // the finger still holds it
  expect(t.acts.slice(2)).toEqual(['down 0']);
  again.up();
  expect(t.acts.slice(2)).toEqual(['down 0', 'up 0']);
  finger(t.area, 2, 200, 400).up();
  t.hands.clicks.lock(true);                                                // within the 250 ms of the tap
  wait(1000);
  expect(t.acts.slice(4)).toEqual(['down 0']);
});

test('a latched key stays down as long as its own button, also when the other one comes and goes', () => {
  t.hands.latch.tap('ControlLeft');
  const left = press(t.left);
  press(t.right, 2).up();
  expect(t.acts).toEqual(['ControlLeft down', 'down 0', 'down 2', 'up 2']);
  left.up();
  expect(t.acts.slice(4)).toEqual(['up 0', 'ControlLeft up']);
});

test('nothing stays down: the system takes the finger, everything is let go, the button is gone', () => {
  press(t.left).cancel();
  expect(t.acts).toEqual(['down 0', 'up 0']);
  const left = press(t.left);
  t.hands.release();
  expect(t.acts.slice(2)).toEqual(['down 0', 'release']);
  expect(t.left.dataset.down).toBeUndefined();
  left.up();                                                                // the finger leaves later: there is nothing to let go
  expect(t.acts).toHaveLength(4);
  press(t.left);
  t.stop();
  expect(t.acts.slice(4)).toEqual(['down 0', 'up 0']);
});

test('a second finger on the same button changes nothing, he who only looks presses nothing, and Enter clicks', () => {
  const left = press(t.left);
  press(t.left, 2).up();
  expect(t.acts).toEqual(['down 0']);
  left.up();
  t.state.mode = 'look';
  press(t.left).up();
  t.left.click();
  expect(t.acts).toEqual(['down 0', 'up 0']);
  t.state.mode = 'trackpad';
  t.right.click();                                                          // without a finger: `detail` is 0
  expect(t.acts.slice(2)).toEqual(['down 2', 'up 2']);
  t.right.dispatchEvent(new MouseEvent('click', { detail: 1 }));            // the one after a press that has counted already
  expect(t.acts).toHaveLength(4);
});

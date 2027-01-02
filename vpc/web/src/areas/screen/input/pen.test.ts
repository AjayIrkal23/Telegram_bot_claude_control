import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { be, point } from '../testing/fakes.ts';
import { table } from '../testing/table.ts';

/** A pen or a real mouse at a phone or tablet: beside the fingers, not in place of them. */
let t: ReturnType<typeof table>;
beforeEach(() => { vi.useFakeTimers(); be('phone'); });
afterEach(() => { t.stop(); be('computer'); });

const by = (kind: 'pen' | 'mouse') => (element: Element, type: string, x: number, y: number, init: PointerEventInit = {}) => {
  const event = new PointerEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, pointerId: 7, pointerType: kind, buttons: type === 'pointerup' ? 0 : 1, ...init });
  Object.defineProperty(event, 'timeStamp', { value: performance.now() });
  element.dispatchEvent(event);
};

for (const kind of ['pen', 'mouse'] as const) {
  test(`a ${kind} on the mouse area does what a finger does there`, () => {
    t = table();
    const at = by(kind);
    at(t.area, 'pointerdown', 200, 400);
    at(t.area, 'pointerup', 200, 400);
    vi.advanceTimersByTime(300);
    expect(t.acts).toEqual(['down 0', 'up 0']);
    at(t.area, 'pointermove', 100, 400, { buttons: 0 });                     // it only passes over it
    at(t.area, 'pointerdown', 200, 400);
    for (let x = 200; x <= 260; x += 10) { vi.advanceTimersByTime(8); at(t.area, 'pointermove', x, 400); }
    at(t.area, 'pointerup', 260, 400);
    vi.advanceTimersByTime(300);
    expect(t.last.x).toBeGreaterThan(0.55);
    expect(t.acts).toEqual(['down 0', 'up 0']);
  });
}

test('the right button of a mouse on the mouse area is no left click', () => {
  t = table();
  by('mouse')(t.area, 'pointerdown', 200, 400, { button: 2, buttons: 2 });
  by('mouse')(t.area, 'pointerup', 200, 400, { button: 2 });
  vi.advanceTimersByTime(300);
  expect(t.acts).not.toContain('down 0');
});

test('a click on the picture goes to its place and does not open the phone\'s keyboard, which would move the picture away under it', () => {
  t = table();
  by('pen')(t.box, 'pointerdown', 110, 170);
  by('pen')(t.box, 'pointerup', 110, 170);
  expect(t.acts).toEqual(['down 0', 'up 0']);
  expect(t.last.x).toBeCloseTo(0.25);
  expect(document.activeElement).not.toBe(t.field);
  point(t.box, 'pointerdown', 110, 170);
  expect(document.activeElement).not.toBe(t.field);
});

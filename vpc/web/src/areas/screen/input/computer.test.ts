import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { toasts } from '../../../core/state/overlays.ts';
import { be, point } from '../testing/fakes.ts';
import { table } from '../testing/table.ts';

/** Mouse, wheel and keyboard of a computer (ui-screen.md 3). */
let t: ReturnType<typeof table>;
beforeEach(() => { vi.useFakeTimers(); be('computer'); });
afterEach(() => t.stop());

const key = (type: 'keydown' | 'keyup', code: string, more: KeyboardEventInit = {}) => {
  const event = new KeyboardEvent(type, { code, key: code.replace(/^Key/, '').toLowerCase(), bubbles: true, cancelable: true, ...more });
  t.field.dispatchEvent(event);
  return event;
};
const mouse = (type: string, x: number, y: number, buttons = 0, more = {}) => point(t.box, type, x, y, { mouse: true, buttons, ...more });

test('the place of the mouse is that of the drawn picture, not of its box', () => {
  t = table();
  mouse('pointermove', 110, 20 + 37.5);                                     // the first line of the picture, under the empty strip
  expect(t.last.x).toBeCloseTo(0.25);
  expect(t.last.y).toBeCloseTo(0);
  vi.advanceTimersByTime(20);
  mouse('pointermove', 210, 21);                                            // in the strip: the nearest edge
  expect(t.last.y).toBe(0);
  vi.advanceTimersByTime(20);
  mouse('pointermove', 410, 300);                                           // and the strip under it
  expect(t.last).toMatchObject({ x: 1, y: 1 });
  t.surface.zoom({ x: 0, y: 37.5 }, 2);                                     // twice as large around its corner
  vi.advanceTimersByTime(20);
  mouse('pointermove', 210, 20 + 37.5 + 112.5);
  expect(t.last.x).toBeCloseTo(0.25);
});

test('buttons have the numbers of the browser, two at once are seen, and one let go outside goes up', () => {
  t = table();
  mouse('pointerdown', 210, 170, 1);
  mouse('pointermove', 210, 170, 3);                                        // the right one too: no event of its own
  mouse('pointermove', 210, 170, 1);
  mouse('pointerup', 210, 170, 0);
  expect(t.acts).toEqual(['down 0', 'down 2', 'up 2', 'up 0']);
  t.sent.length = 0;
  for (const bit of [4, 8, 16]) { mouse('pointerdown', 210, 170, bit); mouse('pointermove', 210, 170, 0); }
  expect(t.acts).toEqual(['down 1', 'up 1', 'down 3', 'up 3', 'down 4', 'up 4']);
  t.sent.length = 0;
  mouse('pointerdown', 210, 170, 1);
  mouse('pointercancel', 210, 170, 0);
  expect(t.acts).toEqual(['down 0', 'up 0']);
});

test('the browser does nothing with the right button and with the side buttons', () => {
  t = table();
  for (const type of ['contextmenu', 'auxclick', 'mousedown', 'mouseup', 'dragstart']) {
    const event = new MouseEvent(type, { bubbles: true, cancelable: true, button: 3 });
    t.box.dispatchEvent(event);
    expect(event.defaultPrevented, type).toBe(true);
  }
});

test('the wheel keeps its unit, a pinch on a trackpad enlarges the view, and Ctrl with the wheel belongs to the PC', () => {
  t = table();
  const wheel = (init: WheelEventInit) => { const event = new WheelEvent('wheel', { cancelable: true, clientX: 210, clientY: 170, ...init }); t.box.dispatchEvent(event); return event; };
  expect(wheel({ deltaY: 100 }).defaultPrevented).toBe(true);
  wheel({ deltaY: 3, deltaMode: 1 });
  wheel({ deltaX: -1, deltaMode: 2 });
  expect(t.sent.filter(({ t: kind }) => kind === 'wheel')).toEqual([
    { t: 'wheel', dx: 0, dy: 100, unit: 'px' }, { t: 'wheel', dx: 0, dy: 3, unit: 'line' }, { t: 'wheel', dx: -1, dy: 0, unit: 'page' },
  ]);
  t.sent.length = 0;
  wheel({ deltaY: -60, ctrlKey: true });
  expect(t.surface.view.zoom).toBeGreaterThan(1.5);
  expect(t.sent).toEqual([]);
  key('keydown', 'ControlLeft', { ctrlKey: true });
  wheel({ deltaY: -100, ctrlKey: true });
  expect(t.acts).toEqual(['ControlLeft down', 'wheel']);
});

test('Shift with a wheel that the browser turned sideways reaches the PC as the wheel it was: the PC turns it by its own Shift', () => {
  t = table();
  const wheel = (init: WheelEventInit) => t.box.dispatchEvent(new WheelEvent('wheel', { cancelable: true, clientX: 210, clientY: 170, ...init }));
  wheel({ deltaX: 40, shiftKey: true });                                  // the PC holds no Shift: sideways stays sideways
  key('keydown', 'ShiftLeft', { shiftKey: true });
  wheel({ deltaX: 100, shiftKey: true });                                 // a Mac and Windows hand it over so
  wheel({ deltaY: 100, shiftKey: true });                                 // Linux does not turn it
  wheel({ deltaX: 3, deltaY: 100, shiftKey: true });                      // a touchpad that goes both ways is left alone
  const ways = t.sent.flatMap((message) => (message.t === 'wheel' ? [[message.dx, message.dy]] : []));
  expect(ways).toEqual([[40, 0], [0, 100], [0, 100], [3, 100]]);
});

test('a caught mouse moves the pointer by its ways, and each way counts once', () => {
  t = table();
  t.hands.mouse.relative = true;
  mouse('pointerrawupdate', 0, 0, 0, { dx: 40, dy: 0 });
  mouse('pointermove', 0, 0, 0, { dx: 40, dy: -22.5 });
  expect(t.hands.pointer.at.x).toBeCloseTo(0.6);
  expect(t.hands.pointer.at.y).toBeCloseTo(0.4);
  expect(t.mark.hidden).toBe(false);                                        // the browser hides its own pointer then
});

test('keys go by their place, the browser gets none of them, and a held one repeats', () => {
  t = table();
  t.field.focus();
  expect(key('keydown', 'KeyW', { ctrlKey: true }).defaultPrevented).toBe(true);
  key('keydown', 'KeyW', { repeat: true });
  key('keyup', 'KeyW');
  expect(key('keydown', 'F5').defaultPrevented).toBe(true);
  key('keyup', 'F5');
  expect(t.acts).toEqual(['KeyW down', 'KeyW down', 'KeyW up', 'F5 down', 'F5 up']);
});

test('Ctrl+V is left to the browser, whose paste event carries the text', () => {
  t = table();
  t.field.focus();
  key('keydown', 'ControlLeft', { ctrlKey: true });
  expect(key('keydown', 'KeyV', { ctrlKey: true }).defaultPrevented).toBe(false);
  const paste = Object.assign(new Event('paste', { cancelable: true }), { clipboardData: { getData: () => 'från här' } });
  t.field.dispatchEvent(paste);
  key('keyup', 'KeyV', { ctrlKey: true });
  key('keyup', 'ControlLeft');
  expect(t.pasted).toEqual(['från här']);
  expect(paste.defaultPrevented).toBe(true);
  expect(t.acts).toEqual(['ControlLeft down', 'ControlLeft up']);
  key('keydown', 'KeyV', { ctrlKey: true, shiftKey: true });                // that is a key of the PC's programs
  expect(t.acts.at(-1)).toBe('KeyV down');
});

/** With every key caught in full screen these reach the page, and no paste event follows them: they would be lost without a word. */
test('Super+V is a key of the PC, and so is Ctrl+V on a Mac, where ⌘V pastes', () => {
  t = table();
  t.field.focus();
  key('keydown', 'MetaLeft', { metaKey: true });
  expect(key('keydown', 'KeyV', { metaKey: true }).defaultPrevented).toBe(true);
  expect(t.acts).toEqual(['MetaLeft down', 'KeyV down']);
  t.stop();
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/159.0');
  t = table('trackpad', { cmdIsCtrl: true });
  t.field.focus();
  key('keydown', 'ControlLeft', { ctrlKey: true });
  key('keydown', 'KeyV', { ctrlKey: true });
  expect(t.acts).toEqual(['ControlLeft down', 'KeyV down']);
  expect(key('keydown', 'KeyV', { metaKey: true }).defaultPrevented).toBe(false);
  vi.restoreAllMocks();
});

test('a paste without text says so', () => {
  t = table();
  t.field.focus();
  toasts.set([]);
  t.field.dispatchEvent(Object.assign(new Event('paste', { cancelable: true }), { clipboardData: { getData: () => '' } }));
  expect(t.pasted).toEqual([]);
  expect(toasts.get().map(({ text }) => text)).toEqual(['There is no text to paste.']);
});

test('while the PC takes no input, the mouse and its wheel move the view of a larger picture, and nothing goes to the PC', () => {
  t = table('look');
  t.surface.zoom({ x: 200, y: 150 }, 3);
  const seen = () => ({ ...t.surface.view });
  const before = seen();
  mouse('pointermove', 210, 170);                                           // it only passes
  expect(seen()).toEqual(before);
  mouse('pointerdown', 210, 170, 1);
  mouse('pointermove', 260, 170, 1);
  mouse('pointerup', 260, 170);
  expect(seen().x).toBeLessThan(before.x);
  mouse('pointermove', 100, 170);
  const dragged = seen();
  t.box.dispatchEvent(new WheelEvent('wheel', { cancelable: true, deltaY: 60 }));
  expect(seen().y).toBeGreaterThan(dragged.y);
  expect(t.sent).toEqual([]);
});

test('without the focus nothing is held any more, and what comes back is not sent twice', () => {
  t = table();
  t.field.focus();
  key('keydown', 'ShiftLeft', { shiftKey: true });
  key('keydown', 'KeyA');
  mouse('pointerdown', 210, 170, 1);
  t.sent.length = 0;
  t.field.blur();
  expect(t.acts).toEqual(['release']);
  expect(t.hands.held.any).toBe(false);
  key('keyup', 'KeyA');
  key('keyup', 'ShiftLeft');
  expect(t.acts).toEqual(['release']);
});

test('while something is held the PC hears from us twice a second, and not a moment longer', () => {
  t = table();
  t.field.focus();
  const pings = () => t.sent.filter(({ t: kind }) => kind === 'ping').length;
  key('keydown', 'ShiftLeft', { shiftKey: true });
  vi.advanceTimersByTime(1600);
  expect(pings()).toBe(3);
  key('keyup', 'ShiftLeft');
  vi.advanceTimersByTime(2000);
  expect(pings()).toBe(3);
});

test('on a Mac ⌘ can be Ctrl, and what it hid goes up with it', () => {
  t = table('trackpad', { cmdIsCtrl: true });
  t.field.focus();
  key('keydown', 'MetaLeft', { metaKey: true });
  key('keydown', 'KeyC', { metaKey: true });
  key('keyup', 'MetaLeft');                                                 // no keyup for C ever comes
  expect(t.acts).toEqual(['ControlLeft down', 'KeyC down', 'KeyC up', 'ControlLeft up']);
  t.stop();
  t = table();
  t.field.focus();
  key('keydown', 'MetaLeft', { metaKey: true });
  expect(t.acts).toEqual(['MetaLeft down']);
});

test('AltGr of Windows is no Ctrl', () => {
  t = table();
  t.field.focus();
  const at = (event: KeyboardEvent) => { Object.defineProperty(event, 'timeStamp', { value: 5000 }); t.field.dispatchEvent(event); };
  at(new KeyboardEvent('keydown', { code: 'ControlLeft', key: 'Control', ctrlKey: true, cancelable: true }));
  at(new KeyboardEvent('keydown', { code: 'AltRight', key: 'AltGraph', ctrlKey: true, altKey: true, cancelable: true }));
  expect(t.acts).toEqual(['ControlLeft down', 'ControlLeft up', 'AltRight down']);
  at(new KeyboardEvent('keydown', { code: 'ShiftLeft', key: 'Shift', ctrlKey: true, altKey: true, shiftKey: true, cancelable: true }));
  expect(t.acts.at(-1)).toBe('ShiftLeft down');                              // AltGr with Shift writes Ż: it does not give the keyboard back
  expect(document.activeElement).toBe(t.field);
});

test('letters that are put together on the computer come as text; Ctrl, Alt and Shift give the keyboard back', () => {
  t = table();
  t.field.focus();
  expect(key('keydown', 'KeyN', { keyCode: 229 } as KeyboardEventInit).defaultPrevented).toBe(false);
  t.field.value = ' न';
  t.field.dispatchEvent(new InputEvent('input'));
  expect(t.acts).toEqual(['"न"']);
  key('keydown', 'ControlLeft', { ctrlKey: true });
  key('keydown', 'AltLeft', { ctrlKey: true, altKey: true });
  key('keydown', 'ShiftLeft', { ctrlKey: true, altKey: true, shiftKey: true });
  expect(document.activeElement).not.toBe(t.field);
  expect(t.hands.held.any).toBe(false);
  expect(t.acts.at(-1)).toBe('release');
});

test('when the line is full, positions wait and only the newest goes', () => {
  let full = true;
  t = table('trackpad', { full: () => full });
  for (let i = 0; i < 20; i += 1) { mouse('pointermove', 110 + i, 170); vi.advanceTimersByTime(8); }
  expect(t.sent).toEqual([]);
  full = false;
  vi.advanceTimersByTime(20);
  expect(t.sent).toHaveLength(1);
  expect(t.last.x).toBeCloseTo(119 / 400);
});

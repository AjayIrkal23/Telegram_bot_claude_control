import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { be } from '../testing/fakes.ts';
import { table } from '../testing/table.ts';
import { difference, REST } from './typing.ts';

/** The keyboards of phones, as sequences of the events that they send. */
let t: ReturnType<typeof table>;
beforeEach(() => { vi.useFakeTimers(); be('phone'); t = table(); t.field.focus(); });
afterEach(() => { t.stop(); be('computer'); });

const fire = (type: string, init: InputEventInit = {}) => t.field.dispatchEvent(type.startsWith('composition') ? new CompositionEvent(type) : new InputEvent(type, init));
/** Android: every key is 229, and the word grows inside a composition. */
const compose = (word: string) => {
  t.field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Unidentified', keyCode: 229, cancelable: true } as KeyboardEventInit));
  t.field.value = REST + word;
  fire('input', { isComposing: true });
};
const endWord = () => { fire('compositionend'); vi.advanceTimersByTime(1); };

test('the difference of two texts', () => {
  expect(difference('hel', 'hello')).toEqual({ gone: 0, text: 'lo' });
  expect(difference('teh', 'the')).toEqual({ gone: 2, text: 'he' });
  expect(difference('a👍', 'a👎')).toEqual({ gone: 1, text: '👎' });
  expect(difference('👨‍👩‍👧', '')).toEqual({ gone: 1, text: '' });
});

test('Android: each letter goes at once, not when the word is finished', () => {
  fire('compositionstart');
  compose('h');
  expect(t.acts).toEqual(['"h"']);
  compose('hi');
  expect(t.acts).toEqual(['"h"', '"i"']);
  endWord();
  expect(t.acts).toEqual(['"h"', '"i"']);
  expect(t.field.value).toBe(REST);
});

test('Android: a word that the keyboard corrects is taken back and written again', () => {
  fire('compositionstart');
  compose('teh');
  compose('the');
  endWord();
  expect(t.acts).toEqual(['"teh"', 'Backspace', 'Backspace', '"he"']);
});

test('the field is not touched while a word is put together, and it is tidied between two words', () => {
  fire('compositionstart');
  t.field.value = ' on';
  fire('input');                                                            // a web view that does not say that it composes
  expect(t.field.value).toBe(' on');
  compose('one');
  expect(t.field.value).toBe(' one');
  fire('compositionend');
  fire('compositionstart');                                                 // the next word begins before the field could be tidied
  vi.advanceTimersByTime(5);
  expect(t.field.value).toBe(' one');
  t.field.value = ' one two';
  fire('input', { isComposing: true });
  endWord();
  expect(t.acts).toEqual(['"on"', '"e"', '" two"']);
  expect(t.field.value).toBe(REST);
});

test('iPhone: letters one by one, two spaces that become a full stop, a swiped word', () => {
  const type = (value: string) => { t.field.value = value; fire('input'); };
  type(' a');
  expect(t.field.value).toBe(REST);
  type(' ß');
  type('. ');
  type(' hello ');
  expect(t.acts).toEqual(['"a"', '"ß"', 'Backspace', '". "', '"hello "']);
});

test('Backspace works in an empty field, again and again', () => {
  for (let i = 0; i < 3; i += 1) { t.field.value = ''; fire('input', { inputType: 'deleteContentBackward' }); }
  expect(t.acts).toEqual(['Backspace', 'Backspace', 'Backspace']);
  expect(t.field.value).toBe(REST);
});

test('Enter is a key, and several lines at once ask first', () => {
  t.field.value = ' ls\n';
  fire('input');
  expect(t.acts).toEqual(['"ls"', 'Enter']);
  t.field.value = ' rm a\nrm b\n';
  fire('input');
  expect(t.acts).toEqual(['"ls"', 'Enter']);
  expect(t.pasted).toEqual(['rm a\nrm b\n']);
});

test('Hindi, Chinese and emoji go as text', () => {
  for (const word of ['नमस्ते', '你好', '👍🏽']) { t.field.value = REST + word; fire('input'); }
  expect(t.acts).toEqual(['"नमस्ते"', '"你好"', '"👍🏽"']);
});

test('a latched Ctrl goes with the next letter and is used up; a locked one is held until it is tapped again', () => {
  const { latch } = t.hands;
  latch.tap('ControlLeft');
  expect(latch.of('ControlLeft')).toBe('once');
  t.field.value = ' C';                                                     // phones begin with a capital
  fire('input');
  expect(t.acts).toEqual(['ControlLeft+KeyC']);
  expect(latch.any).toBe(false);
  t.sent.length = 0;
  latch.tap('AltLeft'); latch.tap('AltLeft');
  expect(latch.of('AltLeft')).toBe('locked');
  t.hands.tap('Tab'); t.hands.tap('Tab');
  latch.tap('AltLeft');
  expect(t.acts).toEqual(['AltLeft down', 'Tab', 'Tab', 'AltLeft up']);
});

test('a latched key goes with a click too', () => {
  t.hands.latch.tap('ShiftLeft');
  t.hands.clicks.click(0);
  expect(t.acts).toEqual(['ShiftLeft down', 'down 0', 'up 0', 'ShiftLeft up']);
  expect(t.hands.latch.any).toBe(false);
});

test('when the keyboard closes, latches and held keys are let go', () => {
  t.hands.latch.tap('ControlLeft'); t.hands.latch.tap('ControlLeft');
  t.hands.clicks.lock(true);
  t.field.blur();
  expect(t.acts.at(-1)).toBe('release');
  expect(t.hands.latch.any).toBe(false);
  expect(t.hands.clicks.locked).toBe(false);
  expect(t.hands.held.any).toBe(false);
});

test('a real keyboard at a tablet: arrows and shortcuts are keys, letters are what the field says', () => {
  const down = (init: KeyboardEventInit) => { const event = new KeyboardEvent('keydown', { cancelable: true, ...init }); t.field.dispatchEvent(event); return event.defaultPrevented; };
  expect(down({ key: 'ArrowUp', code: 'ArrowUp', keyCode: 38 } as KeyboardEventInit)).toBe(true);
  expect(down({ key: 'c', code: 'KeyC', ctrlKey: true, keyCode: 67 } as KeyboardEventInit)).toBe(true);
  expect(down({ key: 'a', code: 'KeyA', keyCode: 65 } as KeyboardEventInit)).toBe(false);
  expect(down({ key: 'Backspace', keyCode: 8 } as KeyboardEventInit)).toBe(false);
  expect(t.acts).toEqual(['ArrowUp', 'ControlLeft+KeyC']);
  t.sent.length = 0;                                                        // with a held key the field would forget which one
  expect(down({ key: 'Backspace', keyCode: 8, ctrlKey: true } as KeyboardEventInit)).toBe(true);
  expect(down({ key: 'Enter', keyCode: 13, shiftKey: true } as KeyboardEventInit)).toBe(true);
  expect(t.acts).toEqual(['ControlLeft+Backspace', 'ShiftLeft+Enter']);
  expect(down({ key: 'v', code: 'KeyV', ctrlKey: true, keyCode: 86 } as KeyboardEventInit)).toBe(false);      // the text of this device, by its paste event
  t.field.dispatchEvent(Object.assign(new Event('paste', { cancelable: true }), { clipboardData: { getData: () => 'from the tablet' } }));
  expect(t.pasted).toEqual(['from the tablet']);
  expect(t.acts).toHaveLength(2);
});

test('⌘ of an Apple keyboard at an iPad or iPhone is meant as Ctrl; the Super key of another keyboard stays Super', () => {
  const copy = (ctrlKey = false) => t.field.dispatchEvent(new KeyboardEvent('keydown', { key: 'c', code: 'KeyC', metaKey: true, ctrlKey, keyCode: 67, cancelable: true } as KeyboardEventInit));
  be('phone', 'Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) Version/18.0 Mobile/15E148 Safari/604.1');
  copy();
  copy(true);
  be('phone', 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Mobile/15E148 Safari/604.1');
  copy();
  be('phone');
  copy();
  expect(t.acts).toEqual(['ControlLeft+KeyC', 'ControlLeft+KeyC', 'ControlLeft+KeyC', 'MetaLeft+KeyC']);
});

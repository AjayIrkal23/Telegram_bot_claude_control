import { describe, expect, it } from 'vitest';
import { clean, difference, special, straight, withHeld } from './typing.ts';

const none = { ctrl: false, alt: false };

/** A shell line that takes keys as the kernel's own line editor does. */
const shell = (keys: string) => {
  const line: string[] = [];
  for (const key of keys) if (key === '\x7f') line.pop(); else line.push(key);
  return line.join('');
};

describe('a phone\'s keyboard', () => {
  it('writes exactly what stands in its field, whatever it corrects', () => {
    // [what stood there, what stands there now]: autocorrect, a swiped word, a dropped word, an emoji, an accent, letters of another script
    const steps: [string, string][] = [
      ['teh', 'the'], ['', 'git status '], ['npm instal', 'npm install'], ['hello', ''], ['a', 'a😀'], ['a😀', 'a'], ['cafe', 'café'], ['ＡＢ', 'AB'],
      ['👨‍👩‍👧', '👨‍👩‍👦'], ['नम', 'नमस्ते'], ['x😀', 'x😁'], ['ls -la', 'ls -l '],
    ];
    for (const [before, after] of steps) expect(shell(before + difference(before, after)), `${before} -> ${after}`).toBe(after);
    expect(difference('teh', 'the')).toBe('\x7f\x7fhe');
  });

  it('sends Enter as Enter', () => expect(difference('ls', 'ls\n')).toBe('\r'));
});

describe('the held Ctrl and Alt of the key row', () => {
  it('makes control characters', () => {
    const ctrl = { ctrl: true, alt: false };
    expect([...'cC[]_ ?@z'].map((key) => withHeld(key, ctrl).charCodeAt(0))).toEqual([3, 3, 27, 29, 31, 0, 127, 0, 26]);
    expect(withHeld('1', ctrl)).toBe('1');
    expect(withHeld('ä', ctrl)).toBe('ä');
  });
  it('puts ESC before a letter, and touches only the first', () => {
    expect(withHeld('b', { ctrl: false, alt: true })).toBe('\x1bb');
    expect(withHeld('c', { ctrl: true, alt: true })).toBe('\x1b\x03');
    expect(withHeld('cat', { ctrl: true, alt: false })).toBe('\x03at');
    expect(withHeld('cat', none)).toBe('cat');
  });
});

describe('keys that are no characters', () => {
  it('sends what xterm sends', () => {
    expect(special('Up')).toBe('\x1b[A');
    expect(special('Up', none, true)).toBe('\x1bOA');
    expect(special('Left', { ctrl: true, alt: false }, true)).toBe('\x1b[1;5D');
    expect(special('Right', { ctrl: false, alt: true })).toBe('\x1b[1;3C');
    expect(special('End', { ctrl: true, alt: true })).toBe('\x1b[1;7F');
    expect(['Esc', 'Tab', 'BackTab', 'Enter', 'NewLine', 'PgUp', 'PgDn', 'Delete', 'Home', 'F1', 'F5', 'F12'].map((name) => special(name)))
      .toEqual(['\x1b', '\t', '\x1b[Z', '\r', '\x1b\r', '\x1b[5~', '\x1b[6~', '\x1b[3~', '\x1b[H', '\x1bOP', '\x1b[15~', '\x1b[24~']);
    expect(special('PgUp', { ctrl: true, alt: false })).toBe('\x1b[5;5~');
    expect(special('Nonsense')).toBe('');
  });
});

describe('text from elsewhere', () => {
  it('loses control characters, and keeps lines, tabs and every script', () => {
    expect(clean('a\x1b[201~b\x03c\x9bd\te\r\nzwei\rdrei\u2028ä你😀')).toBe('a[201~bcd\te\nzwei\ndrei\u2028ä你😀');
  });
  it('gets plain quotes and dashes back', () => {
    expect(straight('echo “a” ‘b’ — –x … „c“')).toBe('echo "a" \'b\' -- -x ... "c"');
  });
});

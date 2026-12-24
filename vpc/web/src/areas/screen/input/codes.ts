/** The key of a US keyboard that writes a character: for a letter of the phone's keyboard that goes with Ctrl, Alt or the like. */
const PLAIN: Record<string, string> = {
  ' ': 'Space', '-': 'Minus', '=': 'Equal', '[': 'BracketLeft', ']': 'BracketRight', '\\': 'Backslash', ';': 'Semicolon', '\'': 'Quote', '`': 'Backquote',
  ',': 'Comma', '.': 'Period', '/': 'Slash', '\n': 'Enter', '\t': 'Tab',
};
const SHIFTED: Record<string, string> = {
  _: 'Minus', '+': 'Equal', '{': 'BracketLeft', '}': 'BracketRight', '|': 'Backslash', ':': 'Semicolon', '"': 'Quote', '~': 'Backquote', '<': 'Comma',
  '>': 'Period', '?': 'Slash', '!': 'Digit1', '@': 'Digit2', '#': 'Digit3', $: 'Digit4', '%': 'Digit5', '^': 'Digit6', '&': 'Digit7', '*': 'Digit8', '(': 'Digit9',
  ')': 'Digit0',
};

/** A capital letter needs no Shift here: phones begin with one, and he means Ctrl+C. */
export function codeFor(letter: string): { code: string; shift: boolean } | null {
  if (/^[a-z]$/i.test(letter)) return { code: `Key${letter.toUpperCase()}`, shift: false };
  if (/^\d$/.test(letter)) return { code: `Digit${letter}`, shift: false };
  if (PLAIN[letter]) return { code: PLAIN[letter], shift: false };
  return SHIFTED[letter] ? { code: SHIFTED[letter], shift: true } : null;
}

const MODIFIER = /^(Control|Shift|Alt|Meta|OS)(Left|Right)$/;
export const isModifier = (code: string): boolean => MODIFIER.test(code);

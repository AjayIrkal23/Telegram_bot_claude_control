/** Text on its way into a terminal: what a phone's keyboard changed, what a paste may hold, what a held Ctrl or Alt makes of a letter. */

const ESC = '\x1b';
const DEL = '\x7f';
/** What a program that takes several lines reads as "a new line, do not send yet": Claude Code and most shells do. */
export const NEW_LINE = `${ESC}\r`;

/** Without control characters but new line and tab (security.md 4, rule 8). The PC does the same once more. */
export const clean = (text: string): string => text.replace(/\r\n?/g, '\n').replace(/[\p{Cc}\p{Cs}]/gu, (one) => (one === '\n' || one === '\t' ? one : ''));

/** An iPhone makes “typographic” signs out of what he typed; a shell knows only the plain ones. */
export const straight = (text: string): string => text
  .replace(/[\u201c\u201d\u201e\u201f\u00ab\u00bb]/g, '"').replace(/[\u2018\u2019\u201a\u201b]/g, '\'')
  .replace(/\u2014/g, '--').replace(/\u2013/g, '-').replace(/\u2026/g, '...').replace(/\u00a0/g, ' ');

/** What a phone's keyboard did to its field, as keys: DEL for each character that is gone, then the new ones. */
export function difference(before: string, after: string): string {
  let same = 0;
  while (same < before.length && same < after.length && before[same] === after[same]) same += 1;
  if (same && /[\uD800-\uDBFF]/.test(before[same - 1])) same -= 1;                 // never through the middle of an emoji
  // The shell takes away one character for each DEL, not what looks like one: an emoji of several parts is several.
  return DEL.repeat([...before.slice(same)].length) + after.slice(same).replace(/\n/g, '\r');
}

export type Held = { ctrl: boolean; alt: boolean };

/** A key typed while Ctrl or Alt is held on the key row. Only the first character: a word from the keyboard's suggestions is no shortcut. */
export function withHeld(text: string, { ctrl, alt }: Held): string {
  if (!text || (!ctrl && !alt)) return text;
  const [first, ...rest] = [...text];
  const code = first.toUpperCase().charCodeAt(0);
  let key = first;
  if (ctrl && first === ' ') key = '\0';
  else if (ctrl && first === '?') key = DEL;
  else if (ctrl && first.length === 1 && code >= 0x40 && code <= 0x5f) key = String.fromCharCode(code & 0x1f);
  return (alt ? ESC : '') + key + rest.join('');
}

const LETTERS: Record<string, string> = { Up: 'A', Down: 'B', Right: 'C', Left: 'D', Home: 'H', End: 'F' };
const NUMBERS: Record<string, number> = {
  Insert: 2, Delete: 3, PgUp: 5, PgDn: 6, F5: 15, F6: 17, F7: 18, F8: 19, F9: 20, F10: 21, F11: 23, F12: 24,
};
const FUNCTIONS: Record<string, string> = { F1: 'P', F2: 'Q', F3: 'R', F4: 'S' };

/** The bytes of a key that is no character, as xterm sends them. `arrows`: the program asked for the second form of the arrow keys. */
export function special(name: string, { ctrl, alt }: Held = { ctrl: false, alt: false }, arrows = false): string {
  const more = 1 + (alt ? 2 : 0) + (ctrl ? 4 : 0);
  if (name === 'Esc') return ESC;
  if (name === 'Tab') return alt ? `${ESC}\t` : '\t';
  if (name === 'BackTab') return `${ESC}[Z`;
  if (name === 'Enter') return alt ? NEW_LINE : '\r';
  if (name === 'NewLine') return NEW_LINE;
  if (LETTERS[name]) return more > 1 ? `${ESC}[1;${more}${LETTERS[name]}` : `${ESC}${arrows ? 'O' : '['}${LETTERS[name]}`;
  if (FUNCTIONS[name]) return more > 1 ? `${ESC}[1;${more}${FUNCTIONS[name]}` : `${ESC}O${FUNCTIONS[name]}`;
  return NUMBERS[name] ? `${ESC}[${NUMBERS[name]}${more > 1 ? `;${more}` : ''}~` : '';
}

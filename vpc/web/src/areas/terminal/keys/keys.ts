import { clean, special, withHeld, type Held } from '../input/typing.ts';

/**
 * A key of the row above a phone's keyboard. `send`: the name of a key (`special`), `text`: characters as they are, `does`: something in the page.
 * Everything he adds himself is a text: `text:<what it types>`.
 */
export type RowKey = {
  id: string; label: string; name: string; send?: string; text?: string; repeat?: boolean;
  does?: 'ctrl' | 'alt' | 'paste' | 'commands' | 'select' | 'hide';
};

const key = (id: string, label: string, name: string, more: Partial<RowKey> = {}): RowKey => ({ id, label, name, send: id, ...more });
const text = (id: string, label: string, name: string, typed: string): RowKey => ({ id, label, name, text: typed });
const control = (letter: string, name: string): RowKey => text(`^${letter}`, `^${letter}`, name, String.fromCharCode(letter.charCodeAt(0) & 0x1f));

/** Eight stand side by side (`keys.module.css`), so the first eight are those that he needs most, and a label is short. */
const FIRST: RowKey[] = [
  key('Esc', 'esc', 'Escape'), key('Tab', 'tab', 'Tab'),
  { id: 'ctrl', label: 'ctrl', name: 'Control for the next key', does: 'ctrl' }, { id: 'alt', label: 'alt', name: 'Alt for the next key', does: 'alt' },
  key('Left', '←', 'Left', { repeat: true }), key('Down', '↓', 'Down', { repeat: true }), key('Up', '↑', 'Up', { repeat: true }), key('Right', '→', 'Right', { repeat: true }),
  key('BackTab', '⇧tab', 'Shift and Tab'), key('NewLine', '⏎ line', 'New line without sending'), { id: 'paste', label: 'paste', name: 'Paste', does: 'paste' },
  { id: 'commands', label: 'cmds', name: 'Saved commands', does: 'commands' },
];
const SECOND: RowKey[] = [
  text('|', '|', 'Pipe', '|'), text('/', '/', 'Slash', '/'), text('~', '~', 'Tilde', '~'), text('-', '-', 'Dash', '-'), text('_', '_', 'Underscore', '_'),
  text('*', '*', 'Star', '*'), key('Home', 'home', 'Home'), key('End', 'end', 'End'), key('PgUp', 'pgup', 'Page up', { repeat: true }), key('PgDn', 'pgdn', 'Page down', { repeat: true }),
  { id: 'select', label: 'select', name: 'Select text', does: 'select' }, { id: 'hide', label: 'hide', name: 'Hide the keyboard', does: 'hide' },
];
/** What can be added from a list. */
export const MORE: RowKey[] = [
  control('C', 'Control C, stop'), control('D', 'Control D, end of input'), control('Z', 'Control Z, into the background'), control('L', 'Control L, clear'),
  control('R', 'Control R, search in the shell'), key('Delete', 'del', 'Delete', { repeat: true }), key('Insert', 'ins', 'Insert'),
  ...Array.from({ length: 12 }, (_, i) => key(`F${i + 1}`, `F${i + 1}`, `F${i + 1}`)),
];

const KNOWN = new Map([...FIRST, ...SECOND, ...MORE].map((one) => [one.id, one]));
const TEXT = 'text:';
const LONGEST_TEXT = 80;
const MOST = 40;

/** Both pages, by the ids of their keys. This is what `prefs` keeps under `term.keys`. */
export type Pages = { first: string[]; second: string[] };
export const USUAL: Pages = { first: FIRST.map(({ id }) => id), second: SECOND.map(({ id }) => id) };

export function keyOf(id: string): RowKey | null {
  if (!id.startsWith(TEXT)) return KNOWN.get(id) ?? null;
  const typed = id.slice(TEXT.length);
  return typed ? { id, label: typed.length > 12 ? `${typed.slice(0, 11)}…` : typed, name: `Types ${typed}`, text: typed } : null;
}

/** What is kept may come from an older version or another device: what nobody knows is left out, and a key stands there once. */
export function readPages(kept: unknown): Pages {
  const { first, second } = (kept ?? {}) as Partial<Pages>;
  if (!Array.isArray(first) || !Array.isArray(second)) return USUAL;
  const seen = new Set<string>();
  const good = (ids: unknown[]) => ids.filter((id): id is string => {
    if (typeof id !== 'string' || seen.has(id) || !keyOf(id)) return false;
    seen.add(id);
    return true;
  });
  const pages = { first: good(first), second: good(second) };
  return pages.first.length + pages.second.length ? pages : USUAL;
}

export type Move = 'left' | 'right' | 'page' | 'away';

export function moved(pages: Pages, id: string, how: Move): Pages {
  const page = pages.first.includes(id) ? 'first' : 'second';
  const other = page === 'first' ? 'second' : 'first';
  const row = [...pages[page]];
  const at = row.indexOf(id);
  if (at < 0) return pages;
  if (how === 'away' || how === 'page') {
    row.splice(at, 1);
    return { ...pages, [page]: row, ...(how === 'page' ? { [other]: other === 'second' ? [id, ...pages.second] : [...pages.first, id] } : {}) } as Pages;
  }
  const to = at + (how === 'left' ? -1 : 1);
  if (to < 0 || to >= row.length) return pages;
  [row[at], row[to]] = [row[to], row[at]];
  return { ...pages, [page]: row };
}

/** Adds a key of the list, or a text of his own. Why it does not, when it does not. */
export function added(pages: Pages, id: string): Pages | string {
  if ([...pages.first, ...pages.second].includes(id)) return 'This key stands in the row already.';
  if (pages.first.length + pages.second.length >= MOST) return `The row takes ${MOST} keys.`;
  return { ...pages, first: [...pages.first, id] };
}

export function ownText(typed: string): { id: string } | string {
  if (!typed) return 'Write what the key types.';
  return typed.length > LONGEST_TEXT ? `At most ${LONGEST_TEXT} characters. Longer ones go into Commands.` : { id: TEXT + typed };
}

/** Signs that can stand in a line, and not a control character like `^C`. */
export const isText = ({ text: typed = '' }: RowKey): boolean => typed !== '' && clean(typed) === typed;

/** What a key sends. A text goes through a held Ctrl or Alt, as a letter of the keyboard does. */
export const bytesOf = (one: RowKey, held: Held, arrows: boolean): string => (one.send ? special(one.send, held, arrows) : withHeld(one.text ?? '', held));

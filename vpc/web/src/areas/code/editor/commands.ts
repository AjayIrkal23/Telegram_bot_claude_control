import { insertBracket } from '@codemirror/autocomplete';
import { cursorCharLeft, cursorCharRight, cursorLineBoundaryBackward, cursorLineBoundaryForward, cursorLineDown, cursorLineUp, indentLess, indentMore, redo, toggleComment, undo } from '@codemirror/commands';
import { getIndentUnit, indentUnit } from '@codemirror/language';
import { countColumn, EditorSelection, type Extension } from '@codemirror/state';
import { EditorView, type Command, type KeyBinding } from '@codemirror/view';
import type { Key } from '../../../core/kit/Lists.tsx';
import type { Place } from '../types/code.ts';

/** With something marked its lines go to the right; without, there comes a step up to the next stop, as in every editor. */
const forward: Command = (view) => {
  const { state } = view;
  if (state.readOnly) return false;
  if (state.selection.ranges.some(({ empty }) => !empty)) return indentMore(view);
  const unit = state.facet(indentUnit);
  view.dispatch(state.update(state.changeByRange((range) => {
    const line = state.doc.lineAt(range.from);
    const wide = getIndentUnit(state);
    const insert = unit === '\t' ? unit : ' '.repeat(wide - (countColumn(line.text.slice(0, range.from - line.from), state.tabSize) % wide));
    return { changes: { from: range.from, insert }, range: EditorSelection.cursor(range.from + insert.length) };
  }), { scrollIntoView: true, userEvent: 'input' }));
  return true;
};
export const tabKey: KeyBinding = { key: 'Tab', run: forward, shift: indentLess };

/** A sign as if he had typed it: a bracket brings its other half, and the other half is not written twice. */
export function type(view: EditorView, sign: string, from?: number, to?: number): void {
  const { state } = view;
  if (state.readOnly) return;
  const bracket = from === undefined && [...sign].length === 1 ? insertBracket(state, sign) : null;
  view.dispatch(bracket ?? (from === undefined ? state.update(state.replaceSelection(sign), { scrollIntoView: true, userEvent: 'input.type' })
    : { changes: { from, to, insert: sign }, selection: { anchor: from + sign.length }, scrollIntoView: true, userEvent: 'input.type' }));
}

/** An iPhone makes “typographic” signs out of quotes and dashes while he types. Code knows only the plain ones. A paste does not come this way. */
const straight = (text: string): string => text
  .replace(/[\u201c\u201d\u201e\u201f]/g, '"').replace(/[\u2018\u2019\u201a\u201b]/g, '\'').replace(/\u2014/g, '--').replace(/\u2013/g, '-').replace(/\u2026/g, '...').replace(/\u00a0/g, ' ');
export const plainSigns = (apple: boolean): Extension => (apple ? EditorView.inputHandler.of((view, from, to, text) => {
  const plain = straight(text);
  if (plain === text) return false;
  const { main } = view.state.selection;
  if (main.from === from && main.to === to) type(view, plain); else type(view, plain, from, to);
  return true;
}) : []);

const RUNS: Record<string, Command> = {
  tab: forward, back: indentLess, undo, redo, left: cursorCharLeft, right: cursorCharRight, up: cursorLineUp, down: cursorLineDown, comment: toggleComment,
  home: cursorLineBoundaryBackward, end: cursorLineBoundaryForward,
};
/** Above the phone's keyboard: eight at a time, the brackets first. */
export const KEYS: Key[] = [
  { id: 'tab', label: 'tab', name: 'Tab' }, ...['{', '}', '(', ')', '[', ']', '='].map((id) => ({ id, label: id })),
  { id: 'undo', label: '↶', name: 'Undo' }, { id: 'redo', label: '↷', name: 'Redo' }, { id: 'left', label: '←', name: 'Left', repeat: true }, { id: 'right', label: '→', name: 'Right', repeat: true },
  { id: 'up', label: '↑', name: 'Up', repeat: true }, { id: 'down', label: '↓', name: 'Down', repeat: true }, ...['"', ';'].map((id) => ({ id, label: id })),
  ...['<', '>', '\'', '`', '/', '\\', ':', '|', '&', '!', '$', '_', '#', '*', '+', '-'].map((id) => ({ id, label: id })),
  { id: 'back', label: '⇤', name: 'Outdent' }, { id: 'comment', label: '//', name: 'Comment on or off' }, { id: 'home', label: 'home', name: 'Beginning of the line' }, { id: 'end', label: 'end', name: 'End of the line' },
];
export function pressKey(view: EditorView, id: string): void {
  if (RUNS[id]) RUNS[id](view); else type(view, id);
}

/** Puts the cursor there, in the middle of the view, and marks what was found. */
export function goTo(view: EditorView, { line, col = 0, len = 0 }: Place): void {
  const { doc } = view.state;
  const at = doc.line(Math.min(Math.max(1, line), doc.lines));
  const from = Math.min(at.from + col, at.to);
  const range = EditorSelection.range(from, Math.min(from + len, at.to));
  view.dispatch({ selection: range, effects: EditorView.scrollIntoView(range, { y: 'center' }), userEvent: 'select' });
}

/** "42" or "42:7", as compilers write it: the first column is 1 there. */
export function placeIn(text: string): Place | null {
  const found = /^\s*:?(\d{1,7})(?:[:,\s]\s*(\d{1,6}))?\s*$/.exec(text);
  return found && Number(found[1]) > 0 ? { line: Number(found[1]), col: Math.max(0, Number(found[2] ?? 1) - 1) } : null;
}

import { indentUnit } from '@codemirror/language';
import type { EditorState } from '@codemirror/state';

/** "2 spaces", "Tab": one step to the right in this file. */
export function unitOf(state: EditorState): string {
  const unit = state.facet(indentUnit);
  return unit === '\t' ? 'Tabs' : `${unit.length} spaces`;
}
const UNITS = [{ v: '  ', label: '2 spaces' }, { v: '    ', label: '4 spaces' }, { v: '\t', label: 'Tabs' }];
/** The usual ones, and that of the file when it has one of its own. */
export function unitsFor(state: EditorState): typeof UNITS {
  const v = state.facet(indentUnit);
  return UNITS.some((unit) => unit.v === v) ? UNITS : [...UNITS, { v, label: unitOf(state) }];
}

/** The keys of the editor, for the list behind "Keys". Ctrl is Cmd on a Mac. */
export const keysOf = (terminal: string): [string, string][] => [
  ['Ctrl S', 'Save'], ['Ctrl P', 'Find file'], ['Ctrl Shift F', 'Search in the project'], ['Ctrl F', 'Find in this file'], ['F3, Shift F3', 'Next and previous place'], ['Ctrl G', 'Go to a line'],
  ['Ctrl `', `${terminal} on and off`], ['Ctrl /', 'Comment on or off'], ['Alt ↑ ↓', 'Move lines'], ['Shift Alt ↑ ↓', 'Copy lines'], ['Ctrl D', 'Mark the next equal word too'], ['Ctrl Alt ↑ ↓', 'One more cursor'],
  ['Ctrl Shift [ ]', 'Fold and unfold'], ['Ctrl Z, Ctrl Y', 'Undo and redo'], ['Tab, Shift Tab', 'Indent and outdent'], ['Esc, then Tab', 'Leave the text without a mouse'],
];

import { SearchQuery } from '@codemirror/search';
import { EditorSelection, type EditorState } from '@codemirror/state';
import { EditorView } from '@codemirror/view';

export type Wanted = { search: string; replace: string; caseSensitive: boolean; wholeWord: boolean; regexp: boolean };
/** What he types is text: `\n` is a backslash and an n, unless he asked for an expression. */
export const queryOf = (wanted: Wanted): SearchQuery => new SearchQuery({ ...wanted, literal: !wanted.regexp });

/** What the search is to look for after Ctrl F. The library takes what is marked as it stands; where he looks for an expression, its signs have to count as themselves. */
export function asMarked({ selection: { main }, doc }: EditorState, { search, regexp }: SearchQuery): string {
  return regexp && doc.sliceString(main.from, main.to) === search ? search.replace(/[\\^$.*+?()[\]{}|]/g, '\\$&') : search;
}

const MOST = 5000;
const LONG_MS = 60;

/** How many places there are and which of them is marked now, 0 when none is. A large file is not counted to the end. */
export function count(state: EditorState, query: SearchQuery): { all: number; now: number; more: boolean } {
  const found = { all: 0, now: 0, more: false };
  if (!query.valid) return found;
  const { from, to } = state.selection.main;
  const end = performance.now() + LONG_MS;
  const places = query.getCursor(state);
  for (let next = places.next(); !next.done; next = places.next()) {
    const place = next.value;
    if (place.to === place.from) continue;
    found.all += 1;
    if (place.from === from && place.to === to) found.now = found.all;
    if (found.all === MOST || performance.now() > end) { found.more = true; break; }
  }
  return found;
}

/** While he types the next place from where he is comes into view, and is marked. */
export function nearest(view: EditorView, query: SearchQuery): void {
  if (!query.valid) return;
  const { state } = view;
  for (const start of [state.selection.main.from, 0]) {
    const places = query.getCursor(state, start);
    for (let next = places.next(); !next.done; next = places.next()) {
      const { from, to } = next.value;
      if (from === to) continue;
      const range = EditorSelection.range(from, to);
      view.dispatch({ selection: range, effects: EditorView.scrollIntoView(range, { y: 'center' }), userEvent: 'select.search' });
      return;
    }
  }
}

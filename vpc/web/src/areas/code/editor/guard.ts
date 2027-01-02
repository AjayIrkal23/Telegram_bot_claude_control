import { getSearchQuery, SearchQuery, searchPanelOpen, setSearchQuery } from '@codemirror/search';
import { Annotation, EditorState, type Extension, type Range, type Text } from '@codemirror/state';
import { Decoration, ViewPlugin, type DecorationSet, type EditorView, type ViewUpdate } from '@codemirror/view';
import { Bell } from '../work/bell.ts';
import { endsIn } from './tryout.ts';

/** `waiting`: not through this text yet. `slow`: it did not come to an end in it. */
type Held = 'waiting' | 'slow';
type Guarded = SearchQuery & { held?: Held };
export const heldAs = (query: SearchQuery): Held | undefined => (query as Guarded).held;
/** The answer of a try comes without a letter and without a move of the cursor: whoever shows it listens here. */
export const answered = new Bell();

/** A query that is not valid is run by nothing in the library: no mark, no F3, no Replace. */
const hold = (query: SearchQuery, held: Held): SearchQuery => Object.assign(new SearchQuery(query), { valid: false, held });
/** What it finds does not depend on the rest: capitals and the expression itself. */
const same = (a: SearchQuery, b: SearchQuery): boolean => a.search === b.search && a.caseSensitive === b.caseSensitive && a.regexp === b.regexp;
const tried = Annotation.define<true>();

/**
 * An expression stands in the editor as a valid one only for a text that it has been through. It is held back in the very step that changes the text or the expression (his
 * own letters, Claude's, Ctrl F with something marked), so that nothing in the page can run it first.
 */
const holding = EditorState.transactionExtender.of((change) => {
  if (change.annotation(tried)) return null;
  const was: Guarded = getSearchQuery(change.startState);
  const next: Guarded = change.effects.reduce((query, effect) => (effect.is(setSearchQuery) ? effect.value : query), was);
  if (!next.regexp || !(next.valid || next.held)) return null;
  const held = change.docChanged || !same(was, next) ? 'waiting' : was.held;
  return !held || next.held === held ? null : { effects: setSearchQuery.of(hold(next, held)) };
});

const mark = Decoration.mark({ class: 'cm-searchMatch' });
/** What the library has just had marked, on the text that the expression has been through. */
function marked(query: SearchQuery, state: EditorState, seen: readonly { from: number; to: number }[]): DecorationSet {
  const found: Range<Decoration>[] = [];
  for (const { from, to } of seen) {
    const places = query.getCursor(state, Math.min(from, state.doc.length), Math.min(to, state.doc.length));
    for (let next = places.next(); !next.done; next = places.next()) if (next.value.from < next.value.to) found.push(mark.range(next.value.from, next.value.to));
  }
  return Decoration.set(found, true);
}

/** Takes what waits through the text beside the page. */
const trying = ViewPlugin.fromClass(class {
  view: EditorView;
  under: { query: SearchQuery; doc: Text; stop: () => void } | null = null;
  /** Stands in for the marks of the library until the answer is there: without it they would blink at every letter. */
  marks = Decoration.none;
  constructor(view: EditorView) { this.view = view; this.look(); }
  update({ startState, state, changes }: ViewUpdate) {
    if (heldAs(getSearchQuery(state)) !== 'waiting' || !searchPanelOpen(state)) this.marks = Decoration.none;
    else {
      const was = getSearchQuery(startState);
      this.marks = (was.valid && searchPanelOpen(startState) ? marked(was, startState, this.view.visibleRanges) : this.marks).map(changes);
    }
    this.look();
  }
  look() {
    const { state } = this.view;
    const query: Guarded = getSearchQuery(state);
    const waiting = query.held === 'waiting';
    if (this.under) {
      if (waiting && this.under.doc === state.doc && same(this.under.query, query)) return;
      this.under.stop();                                    // about another text or another expression: its answer would be a wrong one
      this.under = null;
    }
    if (!waiting) return;
    const stop = endsIn(state.sliceDoc(), query, (good) => {
      this.under = null;
      const now = getSearchQuery(this.view.state);
      this.view.dispatch({ effects: setSearchQuery.of(good ? new SearchQuery(now) : hold(now, 'slow')), annotations: tried.of(true) });
      answered.ring();
    });
    this.under = { query, doc: state.doc, stop };
  }
  destroy() { this.under?.stop(); }
}, { decorations: (plugin) => plugin.marks });

export const guarded: Extension = [holding, trying];

import { MergeView } from '@codemirror/merge';
import { EditorState, type Extension, type StateEffect, type Text } from '@codemirror/state';
import { EditorView, highlightSpecialChars, lineNumbers } from '@codemirror/view';
import { look } from '../editor/look.ts';
import { wrapped } from '../editor/parts.ts';
import { changesTo } from '../lib/shape.ts';
import { noting, unfold, unfolded, type Unfolded } from './folds.ts';
import { DIFF, FOLDED, inOneColumn } from './twoVersions.ts';

/** What brings a text back to a place. */
type Way = StateEffect<unknown>;
/** Where he read in the last drawing: its text, its topmost line, and what he had unfolded. It goes along when Claude has written above it. */
export type Place = { text: Text; line: Way | null; exact: Way | null; open: Unfolded };
export type Drawn = { view: EditorView; place: () => Place; end: () => void };
type How = { columns: boolean; language: Extension; onLine: (line: number) => void; place: Place | null };

function topmost(view: EditorView, box: HTMLElement): Way {
  const { top } = box.getBoundingClientRect();
  const { from } = view.lineBlockAtHeight(top - view.documentTop);
  return EditorView.scrollIntoView(from, { y: 'start', yMargin: (view.coordsAtPos(from)?.top ?? top) - top });
}

/** The topmost line, also when the drawing is asked for it in a box that has got another width: other lines stand there by then, so it is written down while he scrolls. */
function follow(view: EditorView, box: HTMLElement, line: Way | null): { line: () => Way | null; end: () => void } {
  let width = box.clientWidth;
  const keep = () => view.requestMeasure({ key: keep, read: () => { line = topmost(view, box); width = box.clientWidth; } });
  box.addEventListener('scroll', keep, { passive: true });
  return { line: () => (box.clientWidth === width ? topmost(view, box) : line), end: () => box.removeEventListener('scroll', keep) };
}

/**
 * Two texts in one column on a phone and in two on a computer. A tap on a line of the present one opens the file there. A new file, and one that is gone, has nothing to
 * be compared with: its text stands there once, with its colours, on the ground of what came or went.
 */
export function draw(host: HTMLElement, [was, is]: [Text, Text], { columns, language, onLine, place }: How): Drawn {
  const [old, now] = [was.length ? was : null, is.length ? is : null];
  const common = [lineNumbers(), highlightSpecialChars(), look, language, EditorState.readOnly.of(true), EditorView.editable.of(false), wrapped];
  const opens = EditorView.domEventHandlers({
    click: (event, view) => {
      if (!view.state.selection.main.empty || (event.target as Element).closest('.cm-collapsedLines, .cm-deletedChunk')) return false;
      const at = view.posAtCoords({ x: event.clientX, y: event.clientY });
      if (at !== null) onLine(view.state.doc.lineAt(at).number);
      return false;
    },
  });
  const text = now ?? was;
  const changes = place && changesTo(place.text, text);
  const line = place && changes ? place.line?.map(changes) ?? null : null;
  const opened = new Set<number>();
  if (old && now && columns) {
    const both = new MergeView({ parent: host, a: { doc: old, extensions: common }, b: { doc: now, extensions: [common, opens, noting(opened)] }, collapseUnchanged: FOLDED, diffConfig: DIFF });
    if (place && changes) unfold({ now: both.b, before: both.a }, old, place.open, changes);
    const back = () => { if (line) both.b.dispatch({ effects: line }); };
    back();
    // Both sides correct the one scroll position while they measure their lines, so it is set once more when they have.
    let frame = requestAnimationFrame(() => { frame = requestAnimationFrame(back); });
    // Neither of the two scrolls by itself, but the box around both, which the snapshot of the library does not know.
    const seen = follow(both.b, host, line);
    return {
      view: both.b, place: () => ({ text, line: seen.line(), exact: null, open: unfolded(both.b.state, old, opened) }),
      end: () => { cancelAnimationFrame(frame); seen.end(); both.destroy(); },
    };
  }
  const beside = old && now ? [inOneColumn(old), noting(opened)] : EditorView.contentAttributes.of({ class: now ? 'cm-came' : 'cm-went' });
  const view = new EditorView({ parent: host, scrollTo: (changes && place?.exact?.map(changes)) ?? line ?? undefined, state: EditorState.create({ doc: text, extensions: [common, opens, beside] }) });
  if (old && now && place && changes) unfold({ now: view }, old, place.open, changes);
  const seen = follow(view, view.scrollDOM, line);
  return { view, place: () => ({ text, line: seen.line(), exact: view.scrollSnapshot(), open: old && now ? unfolded(view.state, old, opened) : [] }), end: () => { seen.end(); view.destroy(); } };
}

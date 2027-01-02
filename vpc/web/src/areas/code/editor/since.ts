import { Chunk } from '@codemirror/merge';
import { RangeSet, StateEffect, StateField, type EditorState, type Extension, type Range, type Text } from '@codemirror/state';
import { gutterLineClass, GutterMarker, ViewPlugin, type EditorView, type ViewUpdate } from '@codemirror/view';
import { within } from '../lib/compare.ts';

/** A mark beside each line that is not as in the last commit. It is worked out after he has stopped typing: in a large file it takes too long for every key. */

/** The text of the last commit; null: there is none, and no line is marked. */
export const committed = StateEffect.define<Text | null>();
const found = StateEffect.define<RangeSet<GutterMarker>>();

const PAUSE_MS = 400;
const MOST = 5000;
const QUICK = within(60);

class Mark extends GutterMarker {
  elementClass: string;
  constructor(name: string) { super(); this.elementClass = name; }
}
const changed = new Mark('cm-since');
const removed = new Mark('cm-less');

/** Lines (from 1) that are new or different, and lines before which something is missing. */
export function sinceCommit(old: Text, doc: Text): { changed: number[]; removed: number[] } {
  const lines = { changed: [] as number[], removed: [] as number[] };
  for (const { fromB, toB, endB } of Chunk.build(old, doc, QUICK)) {
    const first = doc.lineAt(Math.min(fromB, doc.length)).number;
    if (fromB === toB) { lines.removed.push(first); continue; }
    const last = doc.lineAt(Math.min(endB, doc.length)).number;
    for (let line = first; line <= last && lines.changed.length < MOST; line += 1) lines.changed.push(line);
  }
  return lines;
}

function marksOf(old: Text, doc: Text): RangeSet<GutterMarker> {
  const lines = sinceCommit(old, doc);
  const at = (mark: Mark) => (line: number): Range<GutterMarker> => mark.range(doc.line(line).from);
  return RangeSet.of([...lines.changed.map(at(changed)), ...lines.removed.map(at(removed))], true);
}

const field = StateField.define<{ old: Text | null; marks: RangeSet<GutterMarker> }>({
  create: () => ({ old: null, marks: RangeSet.empty }),
  update(now, { changes, effects }) {
    let { old, marks } = now;
    marks = marks.map(changes);
    for (const effect of effects) {
      if (effect.is(committed)) { old = effect.value; if (!old) marks = RangeSet.empty; }
      if (effect.is(found)) marks = effect.value;
    }
    return { old, marks };
  },
  provide: (own) => gutterLineClass.from(own, ({ marks }) => marks),
});

const looking = ViewPlugin.fromClass(class {
  timer = 0;
  view: EditorView;
  // Nobody types in a view that has just come, back from a difference or another tab: its marks are there at once.
  constructor(view: EditorView) { this.view = view; this.soon(0); }
  update({ docChanged, transactions }: ViewUpdate) {
    if (docChanged || transactions.some(({ effects }) => effects.some((effect) => effect.is(committed)))) this.soon();
  }
  soon(after = PAUSE_MS) { clearTimeout(this.timer); this.timer = window.setTimeout(() => this.look(), after); }
  look() {
    const { doc } = this.view.state;
    const { old } = this.view.state.field(field);
    if (old) this.view.dispatch({ effects: found.of(marksOf(old, doc)) });
  }
  destroy() { clearTimeout(this.timer); }
});

/** How many places are marked now. */
export const marked = (state: EditorState): number => state.field(field).marks.size;
export const since: Extension = [field, looking];

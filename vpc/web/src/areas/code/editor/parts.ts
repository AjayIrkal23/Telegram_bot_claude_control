import { indentUnit, type LanguageSupport } from '@codemirror/language';
import { Compartment, EditorState, RangeSetBuilder, StateEffect, StateField, type ChangeSet, type Extension } from '@codemirror/state';
import { Decoration, EditorView, highlightTrailingWhitespace, highlightWhitespace, ViewPlugin, type DecorationSet, type ViewUpdate } from '@codemirror/view';

/** What can be exchanged while a text is open. Each stands in every state, also in one that no editor shows. */
const writing = new Compartment();
const language = new Compartment();
const indentation = new Compartment();
const lines = new Compartment();
const signs = new Compartment();
/** The PC's version beside his text (work/versions.ts). */
export const merging = new Compartment();

/** He can still mark and copy in a file that he may not write. */
const locked = (can: boolean): Extension => (can ? [] : EditorState.readOnly.of(true));
export const writable = (can: boolean) => writing.reconfigure(locked(can));
export const speaking = (support: LanguageSupport | null) => language.reconfigure(support ?? []);
const steps = (unit: string): Extension => [indentUnit.of(unit), EditorState.tabSize.of(unit === '\t' ? 4 : Math.max(2, unit.length))];
export const stepping = (unit: string) => indentation.reconfigure(steps(unit));
export const wrapping = (on: boolean) => lines.reconfigure(on ? wrapped : []);
export const showing = (on: boolean) => signs.reconfigure(on ? [highlightWhitespace(), highlightTrailingWhitespace()] : []);

export const changeable = (canWrite: boolean, unit: string): Extension =>
  [writing.of(locked(canWrite)), language.of([]), indentation.of(steps(unit)), lines.of([]), signs.of([]), merging.of([])];

/** What follows of a line that breaks stands four signs further in than its beginning, but never beyond two fifths of the width: on a phone nothing would be left for the text. */
const HANG = 4;
const ALWAYS_FITS = 12;
export const hangOf = (line: string): string => {
  const before = /^[ \t]*/.exec(line.slice(0, 80))![0];
  // With a tab in front the browser counts from the beginning of the text, so such a line hangs by the four alone.
  const deep = before.includes('\t') ? HANG : Math.min(before.length, 40) + HANG;
  return deep <= ALWAYS_FITS ? `${deep}ch` : `min(${deep}ch, 40cqi)`;
};
const hang = new Map<string, Decoration>();
const hangBy = (by: string): Decoration => {
  if (!hang.has(by)) hang.set(by, Decoration.line({ attributes: { style: `text-indent: calc(-1 * ${by}); padding-left: calc(${by} + var(--code-side))` } }));
  return hang.get(by)!;
};
const hanging = ViewPlugin.fromClass(class {
  decorations: DecorationSet;
  constructor(view: EditorView) { this.decorations = this.look(view); }
  update({ docChanged, viewportChanged, view }: ViewUpdate) { if (docChanged || viewportChanged) this.decorations = this.look(view); }
  look({ state, visibleRanges }: EditorView): DecorationSet {
    const found = new RangeSetBuilder<Decoration>();
    let last = -1;
    for (const { from, to } of visibleRanges) {
      for (let at = from; at <= to;) {
        const line = state.doc.lineAt(at);
        at = line.to + 1;
        if (line.from <= last) continue;                    // two ranges can lie in one long line
        last = line.from;
        found.add(line.from, line.from, hangBy(hangOf(line.text)));
      }
    }
    return found.finish();
  }
}, { decorations: (plugin) => plugin.decorations });
/** Lines broken as the editor breaks them; two versions are always shown this way. */
export const wrapped: Extension = [EditorView.lineWrapping, hanging];

/** The lines that somebody else has just changed are marked for a moment. */
export const flash = StateEffect.define<ChangeSet>();
const still = StateEffect.define<null>();
const FLASH_MS = 2500;
const MOST = 2000;
const lit = Decoration.line({ class: 'cm-flash' });
const flashing = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(shown, change) {
    let next = shown.map(change.changes);
    for (const effect of change.effects) {
      if (effect.is(still)) next = Decoration.none;
      if (!effect.is(flash)) continue;
      const { doc } = change.state;
      const from = new Set<number>();
      effect.value.iterChangedRanges((_a, _b, begin, end) => {
        for (let at = begin; at <= end && from.size < MOST;) { const line = doc.lineAt(at); from.add(line.from); at = line.to + 1; }
      });
      next = Decoration.set([...from].map((at) => lit.range(at)), true);
    }
    return next;
  },
  provide: (field) => EditorView.decorations.from(field),
});
const calming = ViewPlugin.fromClass(class {
  timer = 0;
  view: EditorView;
  constructor(view: EditorView) { this.view = view; if (view.state.field(flashing).size) this.wait(); }
  update({ transactions }: ViewUpdate) { if (transactions.some(({ effects }) => effects.some((effect) => effect.is(flash)))) this.wait(); }
  wait() { clearTimeout(this.timer); this.timer = window.setTimeout(() => this.view.dispatch({ effects: still.of(null) }), FLASH_MS); }
  destroy() { clearTimeout(this.timer); }
});
/** For tests, and for whoever cannot see a colour: how many lines are marked now. */
export const litLines = (state: EditorState): number => state.field(flashing).size;
export const flashes: Extension = [flashing, calming];

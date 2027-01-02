import { getChunks, uncollapseUnchanged } from '@codemirror/merge';
import type { ChangeDesc, EditorState, Extension, Text } from '@codemirror/state';
import { EditorView } from '@codemirror/view';
import { FOLDED } from './twoVersions.ts';

/** The places of the present text that he has unfolded. The library begins with everything folded again, and Claude may write the file while he reads there. */
export type Unfolded = { from: number; to: number }[];

/** What is the same in both texts: where the library begins to fold it, `at` in the present text and `was` in the old one, and where the next change comes. */
function unchanged(state: EditorState, old: Text): { at: number; was: number; to: number }[] {
  const chunks = getChunks(state)?.chunks ?? [];
  const behind = (text: Text, end: number) => text.line(Math.min(text.lines, text.lineAt(Math.min(text.length, end)).number + FOLDED.margin)).from;
  return [null, ...chunks].map((before, i) => ({ at: before ? behind(state.doc, before.toB) : 0, was: before ? behind(old, before.toA) : 0, to: chunks[i]?.fromB ?? state.doc.length }));
}

/** Writes down what he unfolds. */
export const noting = (opened: Set<number>): Extension => EditorView.updateListener.of(({ transactions }) => {
  for (const { effects } of transactions) for (const one of effects) if (one.is(uncollapseUnchanged)) opened.add(one.value);
});

export const unfolded = (state: EditorState, old: Text, opened: ReadonlySet<number>): Unfolded =>
  unchanged(state, old).filter(({ at }) => opened.has(at)).map(({ at, to }) => ({ from: at, to }));

export function unfold({ now, before }: { now: EditorView; before?: EditorView }, old: Text, places: Unfolded, changes: ChangeDesc): void {
  const again = unchanged(now.state, old).filter(({ at, to }) => places.some((one) => changes.mapPos(one.from, 1) < to && changes.mapPos(one.to, -1) > at));
  if (!again.length) return;
  now.dispatch({ effects: again.map(({ at }) => uncollapseUnchanged.of(at)) });
  before?.dispatch({ effects: again.map(({ was }) => uncollapseUnchanged.of(was)) });
}

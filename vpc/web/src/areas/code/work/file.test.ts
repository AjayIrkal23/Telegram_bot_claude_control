// @vitest-environment jsdom
import { EditorState } from '@codemirror/state';
import { EditorView } from '@codemirror/view';
import { expect, test } from 'vitest';
import { OpenFile } from './file.ts';

test('what is written above the place where he reads moves that place, also while the tab is not in front', () => {
  const file = new OpenFile('/p/a.txt');
  file.state = EditorState.create({ doc: 'one\ntwo\nthree\n' });
  file.scroll = EditorView.scrollIntoView(8);                      // the line "three" is at the top
  file.apply({ changes: { from: 4, insert: 'new by Claude\n' } });
  expect(file.state.doc.line(4).from).toBe(22);
  expect((file.scroll!.value as { range: { head: number } }).range.head).toBe(22);
});

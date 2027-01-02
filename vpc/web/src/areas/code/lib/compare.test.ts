import { Chunk, getChunks } from '@codemirror/merge';
import { ChangeSet, EditorState, Text } from '@codemirror/state';
import { expect, test } from 'vitest';
import { besideHis, DIFF } from '../diff/twoVersions.ts';
import { sinceCommit } from '../editor/since.ts';
import { changesTo } from './shape.ts';

/** 1,200 lines of about 45 signs, as a file of somebody's work: what counts is how far the changes lie apart. */
const FILE = Array.from({ length: 1200 }, (_, i) => (i % 7 ? `  const value${i} = compute(${i}, 'text ${i % 97}');` : i % 2 ? '}' : ''));
const FIVE = [3, 300, 600, 900, 1199];
const [OLD, NOW] = [Text.of(FILE), Text.of(FILE.map((line, i) => (FIVE.includes(i + 1) ? `  const other${i} = ${i};` : line)))];

test('five lines changed far from each other are five places in the difference, not one large one', () => {
  expect(Chunk.build(OLD, NOW, DIFF).map(({ fromB }) => NOW.lineAt(fromB).number)).toEqual(FIVE);
});

test('and beside the text these five lines are marked', () => { expect(sinceCommit(OLD, NOW)).toEqual({ changed: FIVE, removed: [] }); });

test('and what he reads between them stays where it is when Claude writes them', () => {
  expect(NOW.lineAt(changesTo(OLD, NOW).mapPos(OLD.line(700).from + 4)).number).toBe(700);
});

test('a name changed in 170 lines marks these lines and no others', () => {
  const now = Text.of(FILE.map((line, i) => (i % 7 === 3 ? line.replace('compute', 'reckon') : line)));
  const wanted = FILE.flatMap((_, i) => (i % 7 === 3 ? [i + 1] : []));
  expect(sinceCommit(Text.of(FILE), now).changed).toEqual(wanted);
  const chunks = Chunk.build(Text.of(FILE), now, DIFF);
  expect(chunks).toHaveLength(wanted.length);
  expect(chunks.every(({ fromB, changes }) => now.sliceString(fromB + changes[0].fromB, fromB + changes[0].toB).trim() === 'reckon')).toBe(true);
});

test('from any text to any other, to the sign', () => {
  let seed = 7;
  const any = (most: number) => { seed = (seed * 48_271) % 2_147_483_647; return seed % most; };
  const text = () => Text.of(Array.from({ length: 1 + any(9) }, () => ['', 'a', 'b', 'a b', '😀 a', '😁 a', 'a\r'][any(7)]));
  for (let i = 0; i < 3000; i += 1) {
    const [a, b] = [text(), text()];
    const parts = DIFF.override!(a.toString(), b.toString());
    const set = ChangeSet.of(parts.map(({ fromA, toA, fromB, toB }) => ({ from: fromA, to: toA, insert: b.slice(fromB, toB) })), a.length);
    if (!set.apply(a).eq(b)) throw new Error(JSON.stringify([a.toString(), b.toString(), parts]));
  }
});

test('while he compares and writes on, the pieces stay the difference of the two texts', () => {
  let state = EditorState.create({ doc: NOW, extensions: besideHis(OLD, 'mercy') });
  let seed = 11;
  const any = (most: number) => { seed = (seed * 48_271) % 2_147_483_647; return seed % most; };
  for (let i = 0; i < 60; i += 1) {
    const from = any(state.doc.length);
    state = state.update({ changes: { from, to: Math.min(state.doc.length, from + any(120)), insert: ['', 'x', '\n', 'two\nlines'][any(4)] } }).state;
    const { doc } = state;
    let [a, b] = [0, 0];
    for (const { fromA, toA, fromB, toB } of [...getChunks(state)!.chunks, { fromA: OLD.length, toA: 0, fromB: doc.length, toB: 0 }]) {
      if (OLD.sliceString(a, fromA) !== doc.sliceString(b, fromB)) throw new Error(`step ${i}: what lies between two pieces is not the same, at ${b}`);
      [a, b] = [Math.min(toA, OLD.length), Math.min(toB, doc.length)];
    }
  }
  expect(getChunks(state)!.chunks.length).toBeGreaterThan(20);
});

test('more different lines than there are signs to stand for them', () => {
  const [a, b] = ['a', 'b'].map((side) => Text.of(Array.from({ length: 70_000 }, (_, i) => `${side}${i}`)));
  expect(changesTo(a, b).apply(a).eq(b)).toBe(true);
});

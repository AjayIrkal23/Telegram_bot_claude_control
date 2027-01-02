import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { AT, FakeDisk, FakeDrafts, PROJECT } from '../testing/disk.ts';
import { Desk } from './desk.ts';
import type { OpenFile } from './file.ts';
import { look, save } from './versions.ts';

/** Two windows of one browser on the same drafts: the one that he only looks at takes nothing from the one in which he types. */

let disk: FakeDisk;
let drafts: FakeDrafts;
let first: Desk;
let second: Desk;
const window_ = () => Object.assign(new Desk('mercy', drafts), { calls: disk });
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'], now: 1_766_480_000_000 });
  disk = new FakeDisk({ [AT]: 'one\n' });
  drafts = new FakeDrafts();
  first = window_();
});
afterEach(() => { first.forget(); second.forget(); vi.useRealTimers(); });

const later = (ms: number) => vi.advanceTimersByTimeAsync(ms);
const typed = (file: OpenFile, insert: string) => first.updated(file, { state: file.state.update({ changes: { from: 0, insert } }).state, docChanged: true, selectionSet: true } as never);
const kept = () => [...drafts.kept].map(([path, { text }]) => [path, text]);

/** He has typed "v1" in the first window; then the second one opens, finds that draft, and has not read the file yet. */
async function opensLater() {
  await first.arrive(AT);
  const file = first.find(AT)!;
  typed(file, 'v1 ');
  await later(2100);
  second = window_();
  await second.ready;
  return { file, its: second.find(AT)! };
}
/** The first window saves and types on: its draft is another one now than the second window has read. */
async function goesOn(file: OpenFile, saves: boolean) {
  if (saves) { await save(first, file); await later(0); }
  typed(file, 'v2 ');
  await later(2100);
}

for (const saves of [true, false]) {
  test(`the first window ${saves ? 'saves and ' : ''}types on: the second one only opens the tab, and the newer draft stays`, async () => {
    const { file, its } = await opensLater();
    await goesOn(file, saves);
    await second.read(its);
    await later(2100);
    expect(kept()).toEqual([[AT, 'v2 v1 one\n']]);
  });
}

test('the second window shows the file and then hears that it was saved: the newer draft stays', async () => {
  const { file, its } = await opensLater();
  await second.read(its);
  await later(2100);
  await goesOn(file, true);
  await look(second, its);
  await later(0);
  expect([its.text, its.dirty, kept()]).toEqual(['v1 one\n', false, [[AT, 'v2 v1 one\n']]]);
});

test('another window writes in the very moment of the deleting: its draft stays', async () => {
  const { file } = await opensLater();
  const drop = drafts.drop;
  drafts.drop = async (path, text) => {
    await drafts.put(path, { ...drafts.kept.get(path)!, text: 'from the other window\n' });
    await drop(path, text);
  };
  await save(first, file);
  await later(0);
  expect(kept()).toEqual([[AT, 'from the other window\n']]);
});

test('a draft that the first window has saved meanwhile is not written back under a new name', async () => {
  const { file } = await opensLater();
  await save(first, file);
  await later(0);
  second.renamed(`${PROJECT.root}/src`, `${PROJECT.root}/source`);
  await later(2100);
  expect(kept()).toEqual([]);
});

test('the second window gives the folder another name before it has read the file: the newer draft goes along', async () => {
  const { file, its } = await opensLater();
  await goesOn(file, false);
  second.renamed(`${PROJECT.root}/src`, `${PROJECT.root}/source`);
  await later(2100);
  expect(kept()).toEqual([[`${PROJECT.root}/source/app.ts`, 'v2 v1 one\n']]);
  disk.write(its.path, 'one\n');
  await second.read(its);
  await later(2100);
  expect([its.text, kept()]).toEqual(['v2 v1 one\n', [[`${PROJECT.root}/source/app.ts`, 'v2 v1 one\n']]]);
});

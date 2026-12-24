// @vitest-environment jsdom
import { undo } from '@codemirror/commands';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { holds } from '../../../core/state/hold.ts';
import { litLines } from '../editor/parts.ts';
import { AT, FakeDisk, FakeDrafts, PROJECT } from '../testing/disk.ts';
import { sha256 } from '../lib/shape.ts';
import { Desk } from './desk.ts';
import type { OpenFile } from './file.ts';
import { compare, endCompare, heard, keepMine, save, takeTheirs } from './versions.ts';

let disk: FakeDisk;
let drafts: FakeDrafts;
let desk: Desk;
beforeEach(() => { disk = new FakeDisk({ [AT]: 'one\ntwo\nthree\n' }); drafts = new FakeDrafts(); fresh(); });
afterEach(() => { desk.forget(); expect(holds.get()).toBe(0); });

const fresh = () => { desk?.forget(); desk = new Desk('mercy', drafts); desk.calls = disk; };
const open = async (path = AT): Promise<OpenFile> => { await desk.arrive(path); return desk.find(path)!; };
/** As the editor tells it after a key. */
const typed = (file: OpenFile, insert: string) => {
  const { state } = file.state.update({ changes: { from: 0, insert }, userEvent: 'input.type' });
  desk.updated(file, { state, docChanged: true, selectionSet: true } as never);
};
const text = (file: OpenFile) => file.state.doc.toString();
/** The PC tells, and what follows from it is over. */
const tells = async () => { heard(desk, await disk.rows(desk.files.map(({ path }) => path))); await vi.waitFor(() => expect(desk.files.every((file) => !file.looking)).toBe(true)); };
const undone = (file: OpenFile) => undo({ state: file.state, dispatch: (change) => { file.state = change.state; } });

test('what he saved is on the PC, and only the PC says so', async () => {
  const file = await open();
  typed(file, 'zero\n');
  expect(file.dirty).toBe(true);
  expect(holds.get()).toBe(1);
  expect(await save(desk, file)).toBe(true);
  expect(disk.text()).toBe('zero\none\ntwo\nthree\n');
  expect([file.dirty, file.wrong, holds.get()]).toEqual([false, '', 0]);
  expect(await save(desk, file)).toBe(true);
  expect(disk.asked).toHaveLength(1);                              // nothing to save, nothing sent
});

test('Claude writes, and he has nothing of his own: the new text stands there, its lines are marked, Undo does not take it back', async () => {
  const file = await open();
  file.apply({ selection: { anchor: 8 } });                        // before "three"
  disk.write(AT, 'one\nnew by Claude\ntwo\nthree\n');
  await tells();
  expect(text(file)).toBe('one\nnew by Claude\ntwo\nthree\n');
  expect(file.state.selection.main.head).toBe(22);                 // still before "three"
  expect(litLines(file.state)).toBeGreaterThan(0);
  expect([file.dirty, file.trouble]).toEqual([false, null]);
  expect(undone(file)).toBe(false);
});

test('Claude writes while he has changes: both stay, and saving shows both before it writes', async () => {
  const file = await open();
  typed(file, 'mine\n');
  disk.write(AT, 'by Claude\n');
  await tells();
  expect(file.trouble).toMatchObject({ kind: 'changed', kept: false });
  expect(text(file)).toBe('mine\none\ntwo\nthree\n');
  expect(await save(desk, file)).toBe(false);                      // it shows both and has sent nothing
  expect(disk.asked).toHaveLength(0);
  expect(file.comparing?.doc.toString()).toBe('by Claude\n');
  expect(await save(desk, file)).toBe(true);                       // now he has seen it
  expect(disk.text()).toBe('mine\none\ntwo\nthree\n');
  expect([file.trouble, file.comparing]).toEqual([null, null]);
});

test('"Keep mine" takes the line away, not the question: before it is saved he sees both', async () => {
  const file = await open();
  typed(file, 'mine\n');
  disk.write(AT, 'by Claude\n');
  await tells();
  keepMine(desk, file);
  await tells();
  expect(file.trouble).toMatchObject({ kept: true });
  expect(await save(desk, file)).toBe(false);
  expect([disk.asked.length, disk.text()]).toEqual([0, 'by Claude\n']);
  expect(file.comparing).not.toBeNull();
  endCompare(desk, file);                                          // he goes back to writing, having seen it
  typed(file, 'more\n');
  expect(await save(desk, file)).toBe(true);
  expect(disk.text()).toBe('more\nmine\none\ntwo\nthree\n');
});

test('"Take the PC\'s" is his own step, so Undo brings his text back, and that one goes over the version he has seen', async () => {
  const file = await open();
  typed(file, 'mine\n');
  disk.write(AT, 'by Claude\n');
  await tells();
  takeTheirs(desk, file);
  expect([text(file), file.dirty]).toEqual(['by Claude\n', false]);
  expect(undone(file)).toBe(true);
  expect([text(file), file.dirty]).toEqual(['mine\none\ntwo\nthree\n', true]);
  expect(await save(desk, file)).toBe(true);
  expect(disk.text()).toBe('mine\none\ntwo\nthree\n');
});

test('Claude writes in the very moment of saving: the PC refuses, both texts are there, none is lost', async () => {
  const file = await open();
  typed(file, 'mine\n');
  disk.before = () => disk.write(AT, 'by Claude, a moment earlier\n');
  expect(await save(desk, file)).toBe(false);
  expect(disk.text()).toBe('by Claude, a moment earlier\n');
  expect(text(file)).toBe('mine\none\ntwo\nthree\n');
  expect(file.trouble).toMatchObject({ kind: 'changed', kept: false });
  await vi.waitFor(() => expect(drafts.kept.get(AT)?.text).toBe('mine\none\ntwo\nthree\n'), 4000);
  compare(desk, file);
  // and once more while he compares: the one that he has not seen is not written over
  disk.before = () => disk.write(AT, 'by Claude, again\n');
  expect(await save(desk, file)).toBe(false);
  expect(disk.text()).toBe('by Claude, again\n');
  expect([file.comparing?.doc.toString(), (file.trouble as any).theirs.doc.toString()]).toEqual(['by Claude, a moment earlier\n', 'by Claude, again\n']);
  expect(await save(desk, file)).toBe(false);                      // shows the newest one
  expect(file.comparing?.doc.toString()).toBe('by Claude, again\n');
  expect(await save(desk, file)).toBe(true);
  expect(disk.text()).toBe('mine\none\ntwo\nthree\n');
});

test('the PC goes back to the old version while he compares: saving still finds its way', async () => {
  const file = await open();
  typed(file, 'mine\n');
  disk.write(AT, 'by Claude\n');
  await tells();
  compare(desk, file);
  disk.write(AT, 'one\ntwo\nthree\n');                             // git checkout
  await tells();
  expect(await save(desk, file)).toBe(false);
  expect(file.comparing?.doc.toString()).toBe('one\ntwo\nthree\n');
  expect(await save(desk, file)).toBe(true);
});

test('what he types while it is saved stays unsaved, and a second Ctrl S is not forgotten', async () => {
  const file = await open();
  typed(file, 'a');
  const first = save(desk, file);
  typed(file, 'b');
  void save(desk, file);
  expect(await first).toBe(false);
  await vi.waitFor(() => expect(disk.text()).toBe('baone\ntwo\nthree\n'));
  await vi.waitFor(() => expect([file.dirty, file.saving]).toEqual([false, false]));
  expect(disk.asked.map(({ text: sent }) => sent.slice(0, 2))).toEqual(['ao', 'ba']);
});

test('the line breaks: it was saved, but the answer never came', async () => {
  const file = await open();
  typed(file, 'mine\n');
  disk.answerLost = true;
  expect(await save(desk, file)).toBe(false);
  expect([file.dirty, file.wrong]).toEqual([true, 'Not saved: mercy does not answer.']);
  typed(file, 'more\n');
  // He saves again. What is in the way is his own text from before, so there is nothing to ask.
  await save(desk, file);
  await vi.waitFor(() => expect(disk.text()).toBe('more\nmine\none\ntwo\nthree\n'));
  await vi.waitFor(() => expect([file.dirty, file.trouble, file.comparing]).toEqual([false, null, null]));
  // The same, noticed by the topic.
  typed(file, 'x');
  disk.answerLost = true;
  await save(desk, file);
  await tells();
  expect([file.dirty, file.wrong]).toEqual([false, '']);
});

test('without a line nothing is lost, and nothing says "saved"', async () => {
  const file = await open();
  typed(file, 'mine\n');
  disk.away = true;
  expect(await save(desk, file)).toBe(false);
  expect(file.dirty).toBe(true);
  disk.away = false;
  disk.refuse = new VpcError('failed', 'The disk is full.', { reason: 'full' });
  expect(await save(desk, file)).toBe(false);
  expect(file.wrong).toBe('Not saved: The disk is full.');
  disk.refuse = null;
  expect(await save(desk, file)).toBe(true);
});

test('the file is gone: he can write it again, and it does not go over a new one of that name', async () => {
  const file = await open();
  disk.files.delete(AT);
  await tells();
  expect(file.trouble).toEqual({ kind: 'gone' });
  disk.before = () => disk.write(AT, 'somebody was quicker\n');
  expect(await save(desk, file)).toBe(false);
  expect(disk.text()).toBe('somebody was quicker\n');
  disk.files.delete(AT);
  await tells();
  expect(await save(desk, file)).toBe(true);
  expect(disk.asked.at(-1)?.sha256).toBe('');
  expect([file.trouble, file.dirty]).toEqual([null, false]);
});

test('a stale row of the topic changes nothing', async () => {
  const file = await open();
  const old = await disk.rows([AT]);
  typed(file, 'mine\n');
  await save(desk, file);
  heard(desk, old);
  await vi.waitFor(() => expect(file.looking).toBe(false));
  expect([file.trouble, text(file)]).toEqual([null, 'mine\none\ntwo\nthree\n']);
});

test('line ends, the mark at the beginning and odd line ends come back as they were', async () => {
  for (const [before, after] of [['a\r\nb\r\n', 'xa\r\nb\r\n'], ['\ufeffa\nb', '\ufeffxa\nb'], ['a\r\nb\nc\rd\n', 'xa\r\nb\nc\rd\n'], ['', 'x']]) {
    disk.write(AT, before);
    fresh();
    const file = await open();
    typed(file, 'x');
    expect(await save(desk, file)).toBe(true);
    expect(disk.text()).toBe(after);
  }
  // Claude's version with another line end is taken over together with it
  disk.write(AT, 'one\r\ntwo\r\n');
  fresh();
  const file = await open();
  disk.write(AT, 'one\r\ntwo\nodd\r\n');
  await tells();
  typed(file, 'x');
  await save(desk, file);
  expect(disk.text()).toBe('xone\r\ntwo\nodd\r\n');
});

test('a draft of an older version meets a newer one on the PC', async () => {
  drafts.kept.set(AT, { text: 'one\ntwo, mine\nthree\n', sha256: await sha256('one\ntwo\nthree\n'), at: 1 });
  fresh();
  await desk.ready;
  expect(desk.find(AT)?.dirty).toBe(true);                         // the dot is there before anything is read
  let file = await open();
  expect([text(file), file.dirty, file.trouble]).toEqual(['one\ntwo, mine\nthree\n', true, null]);
  expect(undone(file)).toBe(true);                                 // to what is on the PC
  expect(file.dirty).toBe(false);

  drafts.kept.set(AT, { text: 'mine\n', sha256: 'f'.repeat(64), at: 1 });
  fresh();
  file = await open();
  expect(text(file)).toBe('mine\n');
  expect(file.trouble).toMatchObject({ kind: 'changed' });
  expect(await save(desk, file)).toBe(false);
  expect(disk.asked).toHaveLength(0);

  disk.files.delete(AT);
  drafts.kept.set(AT, { text: 'mine\n', sha256: 'f'.repeat(64), at: 1 });
  fresh();
  file = await open();
  expect([text(file), file.trouble?.kind]).toEqual(['mine\n', 'gone']);
});

test('a text longer than the PC takes is not sent', async () => {
  const file = await open();
  typed(file, 'x'.repeat(2 * 1024 * 1024));
  expect(await save(desk, file)).toBe(false);
  expect(file.wrong).toMatch(/up to 2 MB/);
  expect(disk.asked).toHaveLength(0);
  expect(PROJECT.git).toBe(true);
});

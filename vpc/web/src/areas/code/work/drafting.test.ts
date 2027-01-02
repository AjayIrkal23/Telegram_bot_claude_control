import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { readKept } from '../lib/kept.ts';
import { sha256 } from '../lib/shape.ts';
import { AT, FakeDisk, FakeDrafts, PROJECT } from '../testing/disk.ts';
import { Desk } from './desk.ts';
import type { OpenFile } from './file.ts';
import { compare, endCompare, look, save } from './versions.ts';

let disk: FakeDisk;
let drafts: FakeDrafts;
let desk: Desk;
const fresh = () => { desk?.forget(); desk = new Desk('mercy', drafts); desk.calls = disk; };
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'], now: 1_766_480_000_000 });
  disk = new FakeDisk({ [AT]: 'one\n' });
  for (let i = 0; i < 14; i += 1) disk.write(`${PROJECT.root}/f${i}.ts`, `${i}`);
  drafts = new FakeDrafts();
  fresh();
});
afterEach(() => { desk.forget(); vi.useRealTimers(); });

const open = async (path = AT, root = false): Promise<OpenFile> => { await desk.arrive(path, { root }); return desk.find(path, root)!; };
const typed = (file: OpenFile, insert: string, at = desk) => at.updated(file,{ state: file.state.update({ changes: { from: 0, insert } }).state, docChanged: true, selectionSet: true } as never);
const later = (ms: number) => vi.advanceTimersByTimeAsync(ms);
const hide = () => { vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden'); document.dispatchEvent(new Event('visibilitychange')); vi.restoreAllMocks(); };

test('two seconds after a key the text is kept, with the version from which it began, and goes with the saving', async () => {
  const file = await open();
  typed(file, 'a');
  await later(1900);
  expect(drafts.kept.size).toBe(0);
  typed(file, 'b');
  await later(200);
  expect(drafts.kept.get(AT)).toEqual({ text: 'baone\n', sha256: await sha256('one\n'), at: Math.floor(Date.now() / 1000) });
  await save(desk, file);
  await later(0);
  expect(drafts.kept.size).toBe(0);
});

test('a text that he brings back to what is saved needs no draft', async () => {
  const file = await open();
  typed(file, 'a');
  await later(2100);
  expect(drafts.kept.size).toBe(1);
  desk.updated(file, { state: file.state.update({ changes: { from: 0, to: 1 } }).state, docChanged: true } as never);
  await later(2100);
  expect([file.dirty, drafts.kept.size]).toEqual([false, 0]);
});

test('the app goes out of sight: at once, because a phone may end it', async () => {
  typed(await open(), 'a');
  hide();
  await later(0);
  expect(drafts.kept.get(AT)?.text).toBe('aone\n');
});

test('never of a file that holds a secret, by the word of the PC or by what he has just typed', async () => {
  disk.write(AT, 'one\n', { secret: true });
  let file = await open();
  typed(file, 'a');
  await later(2100);
  expect([drafts.kept.size, file.draft]).toEqual([0, 'secret']);
  disk.write(AT, 'one\n', { secret: false });
  fresh();
  file = await open();
  typed(file, 'a');
  await later(2100);
  expect([drafts.kept.size, file.draft]).toEqual([1, 'kept']);
  typed(file, "const t = 'ghp_EXAMPLE0EXAMPLE0EXAMPLE';\n");
  await later(2100);
  expect([drafts.kept.size, file.draft]).toEqual([0, 'secret']);                // also the one from before is gone
});

test('never of a file of root, never in a browser for today only', async () => {
  const file = await open(AT, true);
  typed(file, 'a');
  hide();
  await later(2100);
  expect([drafts.kept.size, file.draft]).toEqual([0, 'root']);
  desk.drafts.guest = true;
  const other = await open();
  typed(other, 'a');
  desk.write();
  await later(2100);
  expect([drafts.kept.size, other.draft, localStorage.getItem('vpc-code:mercy')?.includes(AT) ?? false]).toEqual([0, 'today', false]);
});

test('a browser that keeps nothing says so', async () => {
  drafts.broken = true;
  const file = await open();
  typed(file, 'a');
  await later(2100);
  expect(file.draft).toBe('cannot');
  drafts.broken = false;                                                        // room again: the same text is tried once more
  desk.keepDraft(file);
  await later(0);
  expect([file.draft, drafts.kept.get(AT)?.text]).toEqual(['kept', 'aone\n']);
});

test('the version of a draft moves also when its text does not, and a key right behind "drop" is not lost', async () => {
  const file = await open();
  typed(file, 'a');
  await later(2100);
  disk.write(AT, 'two\n');
  await look(desk, file);
  compare(desk, file);
  endCompare(desk, file);                                                       // he has seen "two", so his text stands on it
  await later(0);
  expect(drafts.kept.get(AT)).toMatchObject({ text: 'aone\n', sha256: await sha256('two\n') });
  desk.drafts.drop(file);
  typed(file, 'b');
  desk.drafts.now();                                                            // before the store has answered the drop
  await later(0);
  expect(drafts.kept.get(AT)?.text).toBe('baone\n');
});

test('after a crash the tab is there with its dot, also when the list of tabs was lost', async () => {
  drafts.kept.set(AT, { text: 'mine\n', sha256: await sha256('one\n'), at: 1 });
  localStorage.clear();
  fresh();
  await desk.ready;
  expect(desk.files.map(({ path, dirty }) => [path, dirty])).toEqual([[AT, true]]);
  const file = await open();
  expect([file.text, file.dirty, file.waiting]).toEqual(['mine\n', true, false]);
  await later(2100);
  expect(drafts.kept.get(AT)?.text).toBe('mine\n');                             // it stays until it is saved
  desk.remove(file);
  await later(0);
  expect(drafts.kept.size).toBe(0);                                              // thrown away
});

test('a file that cannot be read any more does not take his text along', async () => {
  drafts.kept.set(AT, { text: 'mine\n', sha256: 'f'.repeat(64), at: 1 });
  disk.write(AT, 'x'.repeat(2 * 1024 * 1024 + 1));
  fresh();
  const file = await open();
  expect([file.text, file.trouble?.kind]).toEqual(['mine\n', 'unreadable']);
});

test('at most twelve tabs: the thirteenth takes the place of the one not looked at for longest, never of one with changes', async () => {
  const path = (i: number) => `${PROJECT.root}/f${i}.ts`;
  for (let i = 0; i < 12; i += 1) await open(path(i));
  typed(desk.find(path(0))!, 'mine');
  await open(path(12));
  expect(desk.files).toHaveLength(12);
  expect([desk.find(path(0))?.dirty, desk.find(path(1))]).toEqual([true, undefined]);
  for (const file of desk.files) if (!file.dirty) typed(file, 'x');
  const full = vi.fn();
  desk.onFull = full;
  await desk.arrive(path(13));
  expect([full.mock.calls.length, desk.files.length, desk.find(path(13))]).toEqual([1, 12, undefined]);
});

test('the tabs of last time come back with their place', async () => {
  disk.write(AT, 'one\ntwo\nthree\n');
  const file = await open();
  await open(`${PROJECT.root}/f1.ts`);
  await desk.show(file);
  desk.updated(file, { state: file.state.update({ selection: { anchor: 5 } }).state, selectionSet: true } as never);
  hide();                                                                        // the phone ends the app without another word
  fresh();
  expect(desk.files.map(({ path }) => path)).toEqual([AT, `${PROJECT.root}/f1.ts`]);
  expect([desk.active?.path, desk.active?.place, desk.active?.phase]).toEqual([AT, { line: 2 }, 'waiting']);
  expect(readKept('mercy').project).toEqual(PROJECT);
});

test('a new name takes along what is open of it, also of a whole folder', async () => {
  const file = await open();
  typed(file, 'mine ');
  await later(2100);
  desk.renamed(`${PROJECT.root}/src`, `${PROJECT.root}/source`);
  await later(2100);
  expect([file.path, file.dirty, desk.find(`${PROJECT.root}/source/app.ts`)]).toEqual([`${PROJECT.root}/source/app.ts`, true, file]);
  expect([...drafts.kept.keys()]).toEqual([`${PROJECT.root}/source/app.ts`]);
  desk.renamed(`${PROJECT.root}/sour`, '/x');                                   // only a part of the name
  expect(file.path).toBe(`${PROJECT.root}/source/app.ts`);
});

/** A second window of the same browser: a desk of its own on the same drafts, with the same file open and nothing typed. */
async function twoWindows() {
  const second = new Desk('mercy', drafts);
  second.calls = disk;
  await second.ready;
  await second.arrive(AT);
  const file = await open();
  typed(file, 'mine ');
  await later(2100);
  return { file, second, its: second.find(AT)! };
}

test('a second window that closes its unchanged tab, or takes over a change of Claude, leaves the draft of the first one', async () => {
  const { second, its } = await twoWindows();
  disk.write(AT, 'two\n');
  await look(second, its);
  await later(0);
  expect([its.text, drafts.kept.get(AT)?.text]).toEqual(['two\n', 'mine one\n']);
  second.remove(its);
  await later(0);
  expect(drafts.kept.get(AT)?.text).toBe('mine one\n');
  second.forget();
});

test('after "Clear drafts" the next draft of the other window is not this one\'s to delete', async () => {
  const { file, second, its } = await twoWindows();
  expect(await desk.drafts.clear()).toBe(true);
  typed(its, 'theirs ', second);
  await later(2100);
  desk.remove(file);
  await later(0);
  expect(drafts.kept.get(AT)?.text).toBe('theirs one\n');
  second.forget();
});

test('taken off the list of the PC: nothing is written any more', async () => {
  const file = await open();
  typed(file, 'a');
  desk.forget();
  hide();
  await later(2100);
  expect([drafts.kept.size, desk.files.length]).toEqual([0, 0]);
});

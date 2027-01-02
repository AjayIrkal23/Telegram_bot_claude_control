import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { sha256 } from '../lib/shape.ts';
import { AT, FakeDisk, FakeDrafts, PROJECT } from '../testing/disk.ts';
import { Desk } from './desk.ts';
import type { OpenFile } from './file.ts';

/** The same file twice: two taps, a second try while the first is still on its way, another name for what is open. */
vi.setConfig({ testTimeout: 40_000 });
let disk: FakeDisk;
let drafts: FakeDrafts;
let desk: Desk;
const OTHER = `${PROJECT.root}/src/other.ts`;
beforeEach(() => {
  localStorage.clear();
  disk = new FakeDisk({ [AT]: 'one\n', [OTHER]: 'two\n' });
  drafts = new FakeDrafts();
  desk = new Desk('mercy', drafts);
  desk.calls = disk;
});
afterEach(() => desk.forget());

const typed = (file: OpenFile, insert: string) => desk.updated(file, { state: file.state.update({ changes: { from: 0, insert } }).state, docChanged: true, selectionSet: true } as never);
/** Holds the next answer back until it is called. */
const held = () => { let go = () => {}; disk.slow = new Promise<void>((done) => { go = done; }); return () => go(); };
const taken = () => vi.waitFor(() => expect(disk.slow).toBeNull(), 15_000);

test('two taps on a link: the second answer does not take away what he has typed since the first', async () => {
  const late = held();
  const second = desk.arrive(AT);
  await taken();
  await desk.arrive(AT);
  const file = desk.find(AT)!;
  typed(file, 'mine ');
  late();
  await second;
  expect([file.text, file.dirty, desk.files.length]).toEqual(['mine one\n', true, 1]);
});

test('he tries again while the first answer is still on its way: what he types into the first stays when the second comes', async () => {
  const first = held();
  const opens = desk.arrive(AT, { folder: false });
  await taken();
  const file = desk.find(AT)!;
  const late = held();
  const again = desk.read(file);
  await taken();
  first();
  await opens;
  typed(file, 'mine ');
  late();
  await again;
  expect([file.phase, file.text]).toEqual(['open', 'mine one\n']);
});

test('a second try that fails takes no text away that the first one has brought', async () => {
  const first = held();
  const opens = desk.arrive(AT, { folder: false });
  await taken();
  const file = desk.find(AT)!;
  let refuse: (why: VpcError) => void = () => {};
  desk.calls = { open: () => new Promise((_, no) => { refuse = no; }), save: disk.save.bind(disk) };
  const again = desk.read(file);
  first();
  await opens;
  typed(file, 'mine ');
  refuse(new VpcError('offline', 'mercy does not answer.'));
  await again;
  expect([file.phase, file.text]).toEqual(['open', 'mine one\n']);
});

describe('"Clear drafts": what is open stays open', () => {
  const reopened = async () => {
    drafts.kept.set(OTHER, { text: 'not saved\n', sha256: await sha256('two\n'), at: 1 });
    desk.forget();
    desk = new Desk('mercy', drafts);
    desk.calls = disk;
    await desk.arrive(AT);
    return desk.find(OTHER)!;
  };

  test('a tab whose text is only a draft yet keeps it', async () => {
    const file = await reopened();
    expect(await desk.drafts.clear()).toBe(true);
    await desk.show(file);
    expect([file.text, file.dirty, drafts.kept.size]).toEqual(['not saved\n', true, 0]);
  });

  test('nothing is cleared while such a tab cannot be read', async () => {
    const file = await reopened();
    disk.away = true;
    expect(await desk.drafts.clear()).toBe(false);
    expect(drafts.kept.get(OTHER)?.text).toBe('not saved\n');
    disk.away = false;
    await desk.arrive(OTHER);
    expect(file.text).toBe('not saved\n');
  });

  test('what he typed a moment before is not written again afterwards', async () => {
    await desk.arrive(AT);
    typed(desk.find(AT)!, 'mine ');
    await desk.drafts.clear();
    desk.drafts.now();
    await new Promise((done) => { setTimeout(done, 20); });
    expect(drafts.kept.size).toBe(0);
  });
});

test('a file that was not there when he tapped it first is read again when he taps it once more', async () => {
  const later = `${PROJECT.root}/src/by_claude.ts`;
  await desk.arrive(later, { folder: false });
  expect(desk.find(later)?.phase).toBe('failed');
  disk.write(later, 'three\n');
  await desk.arrive(later, { folder: false });
  expect([desk.find(later)?.phase, desk.find(later)?.text]).toEqual(['open', 'three\n']);
});

test('a folder gets another name: a draft in it that waits for its file goes along, and none is lost', async () => {
  drafts.kept.set(OTHER, { text: 'not saved\n', sha256: await sha256('two\n'), at: 1 });
  desk.forget();
  desk = new Desk('mercy', drafts);
  desk.calls = disk;
  await desk.arrive(AT);
  expect(desk.find(OTHER)).toMatchObject({ phase: 'waiting', dirty: true });
  const to = `${PROJECT.root}/source`;
  disk.write(`${to}/other.ts`, 'two\n');
  desk.renamed(`${PROJECT.root}/src`, to);
  const file = desk.find(`${to}/other.ts`)!;
  await desk.show(file);
  expect([file.text, file.dirty]).toEqual(['not saved\n', true]);
  await vi.waitFor(() => expect([...drafts.kept.keys()]).toEqual([`${to}/other.ts`]), 15_000);
});

test('a file takes the name of one that is gone and still has its tab: there is one tab of that name', async () => {
  await desk.arrive(OTHER);
  await desk.arrive(AT);
  disk.files.delete(OTHER);
  disk.write(OTHER, 'one\n');
  desk.renamed(AT, OTHER);
  expect(desk.files.map(({ path }) => path)).toEqual([OTHER]);
  expect([desk.active?.text, desk.active?.path]).toEqual(['one\n', OTHER]);
});

test('only an open file that would land under his unsaved text is in the way of a new name, also inside a folder', async () => {
  const source = `${PROJECT.root}/source`;
  disk.write(`${source}/other.ts`, 'one\n');
  await desk.arrive(OTHER);
  await desk.arrive(AT);
  expect(desk.holds(AT, OTHER)).toBeUndefined();                          // that tab holds nothing that is not saved
  typed(desk.find(OTHER)!, 'mine ');
  expect(desk.holds(source, `${PROJECT.root}/src`)).toBeUndefined();       // nothing open goes along with that folder
  await desk.arrive(`${source}/other.ts`, { folder: false });
  expect(desk.holds(source, `${PROJECT.root}/src`)?.path).toBe(OTHER);
});

test('on Windows a file is one tab, whichever way the name of its folder is written', async () => {
  const own = 'C:\\x\\src\\app.ts';
  disk.write(own, 'one\n');
  await desk.arrive(own, { folder: false });
  await desk.arrive('C:\\x\\src/app.ts', { folder: false });           // as git, the search and Find file name it
  expect(desk.files.map(({ path }) => path)).toEqual([own]);
});

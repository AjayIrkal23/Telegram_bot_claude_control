import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { back, currentPath } from '../../core/state/nav.ts';
import type { GitRow } from './types/code.ts';
import { linesOf as changeLines } from './project/Changes.tsx';
import { linesOf, pieces } from './project/hits.ts';
import { best, score } from './project/names.ts';
import { marksOf, rowsOf } from './project/tree.ts';
import { AT, FakeDisk, PROJECT } from './testing/disk.ts';
import { agent, editorOf, openPage, PHONE, press, useLayout } from './testing/page.tsx';
import { files, GIT, HITS, OLD_APP } from './testing/project.ts';
import { closeDesks } from './work/desk.ts';
import { askedText } from '../../core/testing.tsx';

beforeEach(() => { useLayout(); });
afterEach(() => { closeDesks(); agent(); vi.restoreAllMocks(); });
const click = (target: Element) => settle(async () => { fireEvent.click(target); });
const at = (name: string) => `${PROJECT.root}/${name}`;
const entries = () => screen.getAllByRole('treeitem').map((row) => row.textContent);
const item = (name: string) => screen.getAllByRole('treeitem').find((row) => row.querySelector('.name')?.textContent === name)!;
const line = () => { const { state } = editorOf(); return state.doc.lineAt(state.selection.main.head).number; };

describe('the tree', () => {
  it('shows the way to the open file, git\'s letters, and pale what git ignores', async () => {
    await openPage();
    await waitFor(() => expect(entries()).toContain('app.tsM'));
    expect(entries().slice(0, 4)).toEqual(['.github', 'docs', 'models', 'node_modules']);
    expect(entries()).toContain('src•');
    expect(item('app.ts').getAttribute('aria-selected')).toBe('true');
    expect([item('node_modules').querySelector('.entry')?.getAttribute('data-pale'), item('src').querySelector('.entry')?.getAttribute('data-pale')]).toEqual(['true', null]);
    await click(item('src'));
    expect(entries()).not.toContain('app.tsM');
  });

  it('is used with the keyboard, one stop for Tab', async () => {
    const view = await openPage({ path: [PROJECT.root] });
    const tree = await screen.findByRole('tree');
    await waitFor(() => expect(entries()).toContain('src•'));
    for (let i = 0; i < 4; i += 1) await press('ArrowDown', {}, tree);
    await press('ArrowRight', {}, tree);
    await waitFor(() => expect(entries()).toContain('guard.pyM'));
    for (let i = 0; i < 3; i += 1) await press('ArrowDown', {}, tree);
    await press('Enter', {}, tree);
    await waitFor(() => expect(view.desk.active?.path).toBe(at('src/guard.py')));
  });

  it('says so when a folder has more than the tree takes, instead of ending silently', async () => {
    await openPage({ path: [PROJECT.root], acts: { 'files.list': ({ page }: { page: number }) => ({ entries: page ? [] : [{ name: 'a.ts', type: 'file', size: 1 }], total: 6000 }) } });
    expect(await screen.findByText(/Find file reaches the others/)).toBeTruthy();
  });

  it('makes a file without going over one that is there, and gives another name to what is open', async () => {
    const view = await openPage({ acts: { 'files.rename': true } });
    await click(await screen.findByRole('button', { name: 'More for face_detect' }));
    await click(screen.getByText('New file here'));
    fireEvent.change(screen.getByLabelText('Name, in face_detect'), { target: { value: 'README.md' } });
    await click(screen.getByRole('button', { name: 'Create' }));
    expect((await screen.findByRole('alert')).textContent).toBe('There is something of that name already.');
    fireEvent.change(screen.getByLabelText('Name, in face_detect'), { target: { value: 'a/b' } });
    await click(screen.getByRole('button', { name: 'Create' }));
    expect(screen.getByRole('alert').textContent).toBe('mercy does not take that name.');
    fireEvent.change(screen.getByLabelText('Name, in face_detect'), { target: { value: 'new.py' } });
    await click(screen.getByRole('button', { name: 'Create' }));
    await waitFor(() => expect(view.desk.active?.path).toBe(at('new.py')));
    expect(view.disk.asked.at(-1)).toEqual({ path: at('new.py'), text: '', sha256: '' });

    fireEvent.contextMenu(item('app.ts').firstElementChild!);
    await click(await screen.findByText('Rename'));
    fireEvent.change(screen.getByLabelText('New name'), { target: { value: 'main.ts' } });
    await click(screen.getByRole('button', { name: 'Rename' }));
    await waitFor(() => expect(view.desk.files.map(({ path }) => path)).toContain(at('src/main.ts')));
  });

  it('asks before it moves something to the trash, in the words of the registry', async () => {
    const view = await openPage({ pc: 'girni', path: [AT] });
    await waitFor(() => expect(entries()).toContain('guard.pyM'));
    fireEvent.contextMenu(item('guard.py').firstElementChild!);
    await click(await screen.findByText('Move to the trash'));
    expect(await askedText()).toMatch(/^Move guard\.py to the trash [a-z]+ girni\? .*It may be emptied there without notice\./);
    expect(view.link.ran.some(({ id }) => id === 'files.trash')).toBe(false);
  });
});

it('git says what lies under a folder, also when it names only the folder', () => {
  const marks = marksOf({ ...GIT, rows: [{ path: 'new/', index: '.', work: '?' }, { path: 'a/b.ts', index: 'M', work: '.' }] as GitRow[], ignored: ['dist/', 'x.log'] }, (path) => path.slice(3));
  expect([marks.letter('/p/new/deep/x.ts'), marks.letter('/p/a/b.ts'), marks.letter('/p/a/c.ts'), marks.inside('/p/a')]).toEqual(['?', 'M', '', true]);
  expect([marks.ignored('/p/dist/a.js'), marks.ignored('/p/x.log'), marks.ignored('/p/distance')]).toEqual([true, true, false]);
  const rows = rowsOf('/p', new Map([['/p', [{ name: '.git', type: 'dir', size: 0 }, { name: 'a', type: 'dir', size: 0 }]], ['/p/a', null]]), new Set(['/p/a']), (folder, name) => `${folder}/${name}`, marks);
  expect(rows.map(({ item: { path }, waits }) => [path, waits])).toEqual([['/p/a', true]]);
});

describe('the search', () => {
  const found = { jobs: { rows: [{ id: 'j1', title: 'Search', kind: 'code.search', state: 'done', progress: 1, line: '12 files searched', rows: HITS, started: 1, root: false }] } };
  const look = async (text: string) => {
    await press('f', { ctrlKey: true, shiftKey: true });
    fireEvent.change(screen.getByLabelText('Search in face_detect'), { target: { value: text } });
    await click(screen.getByRole('button', { name: 'Search' }));
  };

  it('asks the PC, groups by file, and a place opens while the list stays', async () => {
    const view = await openPage({ topics: found, acts: { 'code.search': { job: 'j1' } } });
    fireEvent.click(document.body);
    await press('f', { ctrlKey: true, shiftKey: true });
    fireEvent.change(screen.getByLabelText('Only in these files'), { target: { value: '*.ts, src/' } });
    await click(screen.getByRole('button', { name: 'Whole words' }));
    await look('guard');
    expect(view.link.ran.find(({ id }) => id === 'code.search')?.args).toEqual({ root: PROJECT.root, q: 'guard', case: false, word: true, regex: false, only: ['*.ts', 'src/'] });
    await waitFor(() => expect(screen.getByText('5 lines in 4 files')).toBeTruthy());
    expect(within(screen.getByRole('listbox', { name: 'Found places' })).getAllByRole('option')).toHaveLength(9);
    await click(screen.getByText('class', { exact: false, selector: '.code' }));
    await waitFor(() => expect(view.desk.active?.path).toBe(at('src/guard.py')));
    await waitFor(() => expect(line()).toBe(9));
    const { state } = editorOf(/^guard/);
    expect(state.sliceDoc(state.selection.main.from, state.selection.main.to)).toBe('Guard');
    expect(screen.getByText('5 lines in 4 files')).toBeTruthy();
  });

  it('is stopped without a question, and says what is wrong with an expression', async () => {
    const view = await openPage({ topics: { jobs: { rows: [{ ...found.jobs.rows[0], state: 'running', rows: HITS.slice(0, 1) }] } }, acts: { 'code.search': ({ q }: any) => { if (q === '(') throw new VpcError('bad_args', 'This expression does not work: missing )'); return { job: 'j1' }; } } });
    await look('guard');
    await waitFor(() => expect(screen.getByText('1 line in 1 file so far')).toBeTruthy());
    await click(screen.getByRole('button', { name: 'Stop' }));
    expect(view.link.ran.at(-1)).toMatchObject({ id: 'job.cancel', args: { id: 'j1' } });
    expect(screen.getByText(/^1 line in 1 file\. Stopped/)).toBeTruthy();
    await look('(');
    await waitFor(() => expect(screen.getByText('This expression does not work: missing )')).toBeTruthy());
  });

  it('that ran out of time before it found a place does not claim that there is none', async () => {
    await openPage({ topics: { jobs: { rows: [{ ...found.jobs.rows[0], line: 'Stopped after 20 seconds', rows: [] }] } }, acts: { 'code.search': { job: 'j1' } } });
    await look('guard');
    await waitFor(() => expect(screen.getByText('Stopped after 20 seconds before anything was found.')).toBeTruthy());
    expect(screen.queryByText(/is in no file/)).toBeNull();
  });

  it('marks the place in a line that was cut', () => {
    expect(pieces(HITS[4])).toEqual([expect.stringMatching(/^….{16}$/), 'guard', expect.stringMatching(/^\.watch/)]);
    expect(pieces(HITS[1])).toEqual(['class ', 'Guard', ':']);
    expect(linesOf(HITS).filter(({ kind }) => kind === 'file')).toHaveLength(4);
  });
});

describe('what git says', () => {
  it('shows the difference in one column on a phone, and that is only to look at as well', async () => {
    agent(PHONE);
    useLayout(390);
    await openPage({ acts: { 'code.diff': { old: OLD_APP, new: files()[AT] } } });
    await click(screen.getByRole('button', { name: /^app\.ts: files, search and changes$/ }));
    await click(await screen.findByRole('tab', { name: 'Changes 5' }));
    await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('app.ts'))!);
    await waitFor(() => expect(document.querySelector('.cm-deletedChunk')).not.toBeNull());
    expect(document.querySelector('.cm-mergeView')).toBeNull();
    expect(document.querySelector('.cm-deletedChunk')!.closest('.cm-editor')!.querySelectorAll('button')).toHaveLength(0);
  });

  it('keeps staged and not staged apart, and shows the difference in two columns', async () => {
    expect(changeLines({ ...GIT, rows: [...GIT.rows, { path: 'both.txt', index: 'U', work: 'U' }] }).map((one) => (one.kind === 'title' ? one.text : `${one.row.path} ${one.base}`))).toEqual([
      'In conflict', 'both.txt head', 'Not staged', 'src/app.ts index', 'src/guard.py index', 'src/new_face.py index', 'tests/old_test.py index', 'Staged', 'src/guard.py head', 'src/hold.ts head']);
    const asked: unknown[] = [];
    const view = await openPage({ path: [PROJECT.root], acts: { 'code.diff': (args: any) => { asked.push(args); return { old: OLD_APP, new: files()[AT] }; } } });
    await click(await screen.findByRole('tab', { name: 'Changes 5' }));
    expect(screen.getByText('camera-by-name, 2 ahead', { selector: 'p' })).toBeTruthy();
    expect(screen.getAllByRole('option').map((row) => row.textContent)).not.toContain('Not staged');             // a heading is no choice
    await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('app.ts'))!);
    await waitFor(() => expect(document.querySelectorAll('.cm-mergeView .cm-changedLine').length).toBeGreaterThan(1));
    expect(asked).toEqual([{ path: AT, base: 'index' }]);
    expect(document.querySelectorAll('.cm-mergeView button')).toHaveLength(0);                    // only to look at
    expect(view.link.ran.some(({ id }) => /save|write|commit/.test(id))).toBe(false);
  });

  it('is absent without a repository, and says why when it is somebody else\'s', async () => {
    const disk = Object.assign(new FakeDisk(files()), { project: { ...PROJECT, git: false } });
    await openPage({ disk, topics: { git: undefined } });
    expect(screen.queryByRole('tab', { name: /Changes/ })).toBeNull();
    closeDesks();
    document.body.innerHTML = '';
    await openPage({ topics: { git: { root: null, why: 'not_yours' } } });
    await click(screen.getAllByRole('tab', { name: 'Changes' })[0]);
    expect(screen.getByText('git does not read this folder, because it belongs to somebody else.')).toBeTruthy();
  });
});

it('Find file: the list is fetched once, and again when what he wants is not in it; a line goes along', async () => {
  let names = ['src/app.ts', 'src/guard.py'];
  const view = await openPage({ acts: { 'code.names': () => ({ names, more: false }) } });
  const asked = () => view.link.ran.filter(({ id }) => id === 'code.names').length;
  const look = async (text: string) => { await press('p', { ctrlKey: true }); await settle(async () => { fireEvent.change(await screen.findByPlaceholderText(/^A part of the name/), { target: { value: text } }); }); };
  await look('gua:9');
  await waitFor(() => expect(screen.getAllByRole('option').map((one) => one.textContent)).toEqual(['guard.py src']));
  await settle(async () => { fireEvent.submit(screen.getByPlaceholderText(/^A part of the name/).closest('form')!); });
  await waitFor(() => expect(view.desk.active?.path).toBe(at('src/guard.py')));
  await waitFor(() => expect(line()).toBe(9));
  await look('app');
  await settle(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'Close' }).at(-1)!); });
  expect(asked()).toBe(1);
  names = [...names, 'src/by_claude.ts'];
  const now = Date.now();
  vi.spyOn(Date, 'now').mockReturnValue(now + 10_000);
  await look('claude');
  await waitFor(() => expect(screen.getAllByRole('option').map((one) => one.textContent)).toContain('by_claude.ts src'));
  expect(asked()).toBe(2);
});

it('Find file is within reach of a finger while a file is open, not only of Ctrl P', async () => {
  agent(PHONE);
  useLayout(390);
  await openPage({ acts: { 'code.names': { names: ['src/guard.py'], more: false } } });
  await click(screen.getByRole('button', { name: /^app\.ts: files, search and changes$/ }));
  await click(await screen.findByRole('button', { name: 'Find file' }));
  expect(await screen.findByPlaceholderText(/^A part of the name/)).toBeTruthy();
});

it('"Read the folder again" on a phone reads it, and the list of the files stays open', async () => {
  agent(PHONE);
  useLayout(390);
  const view = await openPage();
  await click(screen.getByRole('button', { name: /^app\.ts: files, search and changes$/ }));
  await click(await screen.findByRole('button', { name: 'More for face_detect' }));
  const reads = () => view.link.ran.filter(({ id }) => id === 'files.list').length;
  const before = reads();
  await click(screen.getByText('Read the folder again'));
  await waitFor(() => expect(reads()).toBeGreaterThan(before));
  // The sheet that stays, not one that is on its way out.
  await waitFor(() => expect([...document.querySelectorAll<HTMLElement>('dialog[open]')].filter((one) => !('closing' in one.dataset)).map((one) => Boolean(one.querySelector('[role="tree"]')))).toEqual([true]));
});

it('Back closes the difference before it leaves the page', async () => {
  await openPage({ acts: { 'code.diff': { old: OLD_APP, new: files()[AT] } } });
  await click(await screen.findByRole('tab', { name: 'Changes 5' }));
  await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('app.ts'))!);
  expect(await screen.findByRole('region', { name: /^What changed in app\.ts/ })).toBeTruthy();
  await settle(async () => back());
  expect(screen.queryByRole('region', { name: /^What changed in app\.ts/ })).toBeNull();
  expect(currentPath()).toEqual(['mercy', 'files', 'code', AT]);
});

it('a file is found by parts of its name, the likely one first', () => {
  const names = ['src/app.ts', 'src/app.test.ts', 'docs/application.md', 'src/areas/apple.ts', 'lib/snapshot.ts', 'README.md'];
  expect(best(names, 'app.ts')[0]).toBe('src/app.ts');
  expect(best(names, 'apts')).toContain('src/app.test.ts');
  expect(best(names, 'app src')).toEqual(expect.arrayContaining(['src/app.ts', 'src/app.test.ts', 'src/areas/apple.ts']));
  expect(best(names, 'app src')).not.toContain('docs/application.md');
  expect([best(names, 'xyz'), best(names, '  ')]).toEqual([[], []]);
  expect(score('src/GuardView.tsx', 'gv')!).toBeGreaterThan(score('src/ground_level_view.tsx', 'gv')! - 100);
  const many = Array.from({ length: 50_000 }, (_, i) => `packages/part${i % 90}/src/components/view${i}.tsx`);
  const began = performance.now();
  expect(best(many, 'view499')[0]).toMatch(/view499\d*\.tsx$/);
  expect(performance.now() - began).toBeLessThan(1500);
});

import { Text, type Extension } from '@codemirror/state';
import { EditorView } from '@codemirror/view';
import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { wrapped } from '../editor/parts.ts';
import { FakeDisk, PROJECT } from '../testing/disk.ts';
import { flush, openPage, useLayout } from '../testing/page.tsx';
import { GIT } from '../testing/project.ts';
import { closeDesks } from '../work/desk.ts';
import { besideHis, inOneColumn } from './twoVersions.ts';

afterEach(() => { closeDesks(); vi.restoreAllMocks(); });

const GUARD = `${PROJECT.root}/src/guard.py`;
const click = async (element: HTMLElement) => { await settle(async () => { fireEvent.click(element); }); };
const region = () => screen.getByRole('region', { name: /^guard\.py, / });
/** The present text: the only one, or the right one of two. */
const lines = () => [...region().querySelectorAll('.cm-content')].at(-1)!.textContent;

it('a difference of a file that is not open follows what Claude writes, and stays where he reads', async () => {
  useLayout();
  let now = 'one\ntwo\n';
  let reads = 0;
  const view = await openPage({ path: [PROJECT.root], acts: { 'code.diff': () => { reads += 1; return { old: 'one\n', new: now }; } } });
  const tells = async (sha256: string) => { await settle(async () => { view.link.tell('code_files', { rows: [{ path: GUARD, sha256, size: 1, mtime: 1 }] }); }); await flush(30); };
  await click(await screen.findByRole('tab', { name: 'Changes 5' }));
  await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('guard.py'))!);
  await waitFor(() => expect(lines()).toContain('two'));
  await tells('a'.repeat(64));
  const drawn = region().querySelector('.cm-editor');
  region().scrollTop = 120;

  const before = reads;
  now = 'one\ntwo\n';
  await tells('b'.repeat(64));
  expect([reads > before, region().querySelector('.cm-editor') === drawn]).toEqual([true, true]);        // the same text is not drawn again

  now = 'one\ntwo\nby Claude\n';
  await tells('c'.repeat(64));
  await waitFor(() => expect(lines()).toContain('by Claude'));
  expect(region().scrollTop).toBe(120);
});

it('in two columns a long line is broken, and not cut off at the edge of its column', async () => {
  useLayout();
  await openPage({ path: [PROJECT.root], acts: { 'code.diff': () => ({ old: 'one\n', new: 'one\ntwo\n' }) } });
  await click(await screen.findByRole('tab', { name: 'Changes 5' }));
  await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('guard.py'))!);
  await waitFor(() => expect(lines()).toContain('two'));
  expect([...region().querySelectorAll('.cm-content')].map((column) => column.classList.contains('cm-lineWrapping'))).toEqual([true, true]);
});

it('what follows of a broken old line hangs four signs behind its own beginning, like that of the present one', async () => {
  const [was, is] = ['a\n        deep(1);\nb', 'a\n        deep(2);\nb'].map((text) => Text.of(text.split('\n')));
  const hangs = async (extensions: Extension) => {
    const view = new EditorView({ parent: document.body, doc: is, extensions });
    await Promise.resolve();
    const found = ['.cm-deletedLine', '.cm-changedLine'].map((name) => view.contentDOM.querySelector<HTMLElement>(name)!.style.textIndent);
    view.destroy();
    return found;
  };
  const twelve = 'calc(-12ch)';
  expect([await hangs([inOneColumn(was), wrapped]), await hangs(besideHis(was, 'mercy'))]).toEqual([[twelve, twelve], [twelve, twelve]]);
});

it.each([
  ['new', { old: null, new: 'def a():\n  pass\n' }, 'cm-came'], ['deleted', { old: 'def a():\n  pass\n', new: null }, 'cm-went'],
  ['new, where an empty one was', { old: '', new: 'def a():\n  pass\n' }, 'cm-came'],
])('a file that is %s stands there once, with its line numbers and without a line that nobody took away', async (_, answer, ground) => {
  useLayout();
  await openPage({ path: [PROJECT.root], acts: { 'code.diff': () => answer } });
  await click(await screen.findByRole('tab', { name: 'Changes 5' }));
  await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('guard.py'))!);
  await waitFor(() => expect(lines()).toContain('pass'));
  const all = (name: string) => [...region().querySelectorAll(name)];
  expect([all('.cm-content').length, all('.cm-deletedChunk, .cm-changedText').length, all(`.${ground}`).length]).toEqual([1, 0, 1]);
  expect(all('.cm-lineNumbers .cm-gutterElement').map((one) => one.textContent)).toContain('2');
  expect(screen.queryByRole('button', { name: 'Next change' })).toBeNull();                              // there is nothing to step to
});

it.each([
  ['a new file without a text', { old: null, new: '' }, 'guard.py is empty.'], ['a deleted file that had none', { old: '', new: null }, 'guard.py was empty.'],
  ['only the line ends', { old: 'one\ntwo\n', new: 'one\r\ntwo\r\n' }, 'guard.py differs only in its line ends (LF before, CRLF now).'],
  ['only the mark at the beginning, and the name', { old: '\ufeffone\n', new: 'one\n', from: 'src/old.py' }, 'guard.py differs only in the mark at its beginning (gone) and its name.'],
  ['only the name', { old: 'one\n', new: 'one\n', from: 'src/old.py' }, 'guard.py differs only in its name.'],
  ['nothing', { old: 'one\n', new: 'one\n' }, 'guard.py is the same as what is staged.'],
  ['neither here nor there', { old: null, new: null }, 'guard.py is neither on mercy nor among what is staged.'],
])('says what differs when it is %s', async (_, answer, says) => {
  useLayout();
  await openPage({ path: [PROJECT.root], acts: { 'code.diff': () => answer } });
  await click(await screen.findByRole('tab', { name: 'Changes 5' }));
  await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('guard.py'))!);
  expect(await screen.findByText(says)).toBeTruthy();
  expect(Boolean(screen.queryByRole('button', { name: 'Open the file' }))).toBe(answer.new !== null);
});

it('above the difference of another file, nothing offers to save the file underneath', async () => {
  useLayout();
  await openPage({ acts: { 'code.diff': () => ({ old: 'one\n', new: 'two\n' }) } });
  expect(screen.getByRole('button', { name: 'Save' })).toBeTruthy();
  await click(await screen.findByRole('tab', { name: 'Changes 5' }));
  await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('guard.py'))!);
  await waitFor(() => expect(lines()).toContain('two'));
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull();
  expect(screen.getByRole('tab', { name: 'app.ts' }).getAttribute('aria-selected')).toBe('false');
  await click(screen.getByRole('tab', { name: 'app.ts' }));                // back to the text, with all that belongs to it
  expect(screen.getByRole('button', { name: 'Save' })).toBeTruthy();
});

it('on Windows, where git writes the other slash, the last commit and what is staged can be chosen too', async () => {
  useLayout();
  const root = 'C:\\Users\\x\\code';
  const disk = Object.assign(new FakeDisk({ [`${root}\\src\\guard.py`]: 'one\n' }), { project: { root, name: 'code', git: true } });
  await openPage({ system: 'windows', disk, path: [`${root}\\src\\guard.py`], topics: { git: { ...GIT, root: 'C:/Users/x/code' } }, acts: { 'code.diff': () => ({ old: 'one\n', new: 'two\n' }), 'files.list': { entries: [], total: 0 } } });
  await click(await screen.findByRole('button', { name: 'More' }));
  await click(screen.getByText('What changed since the last commit'));
  await waitFor(() => expect(lines()).toContain('two'));
  expect(screen.getByText('Staged')).toBeTruthy();
});

it('a file that has become too large says so instead of showing what it was, and comes back', async () => {
  useLayout();
  let large = false;
  const view = await openPage({ path: [PROJECT.root], acts: { 'code.diff': () => { if (large) throw new VpcError('refused', 'No.', { reason: 'large' }); return { old: 'one\n', new: 'one\ntwo\n' }; } } });
  const tells = async (sha256: string) => { await settle(async () => { view.link.tell('code_files', { rows: [{ path: GUARD, sha256, size: 1, mtime: 1 }] }); }); await flush(30); };
  await click(await screen.findByRole('tab', { name: 'Changes 5' }));
  await click(screen.getAllByRole('option').find((row) => row.textContent?.startsWith('guard.py'))!);
  await waitFor(() => expect(lines()).toContain('two'));

  large = true;
  await tells('a'.repeat(64));
  await waitFor(() => expect(screen.getByText('guard.py is too large to compare here.')).toBeTruthy());
  large = false;
  await tells('b'.repeat(64));
  await waitFor(() => expect(lines()).toContain('two'));
});

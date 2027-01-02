import { getSearchQuery } from '@codemirror/search';
import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { AT, FakeDisk, PROJECT } from '../testing/disk.ts';
import { agent, editorOf, flush, openPage, PHONE, press, type, useLayout } from '../testing/page.tsx';
import { closeDesks } from '../work/desk.ts';

afterEach(() => { closeDesks(); agent(); vi.restoreAllMocks(); });

const click = async (name: string | RegExp) => {
  const button = await screen.findByRole('button', { name });
  await settle(async () => { fireEvent.click(button); });
};
const BIG = `${PROJECT.root}/data.json`;
const refusedAs = (reason: string) => () => { throw new VpcError('refused', 'No.', { reason, size: 14_680_064 }); };

it('a file that is too large can be looked into right here, in pieces and with a search', async () => {
  useLayout();
  const asked: unknown[] = [];
  await openPage({
    path: [BIG],
    acts: {
      'code.open': refusedAs('large'),
      'files.stat': { name: 'data.json', type: 'file', size: 14_680_064, mtime: 1_766_480_000, mime: 'application/json', path: BIG },
      'files.read': (args: unknown) => { asked.push(args); return { text: '{"first": 1}\n', size: 14_680_064, binary: false }; },
    },
  });
  await click('Look into it');
  const sheet = within(await waitFor(() => screen.getByRole('dialog')));
  expect(await sheet.findByPlaceholderText('Find in this text')).toBeTruthy();
  expect(sheet.getByRole('button', { name: /^Read on/ })).toBeTruthy();
  expect(asked).toEqual([{ path: BIG, offset: 0, limit: 262_144, tail: false }]);
  expect(document.querySelector('[class*="status"]')).toBeNull();     // no empty strip below what cannot be opened
});

it('a large file of root is looked into as root, not as himself, and stands there under one name only', async () => {
  useLayout();
  const view = await openPage({ path: ['/var/log/syslog.1', '', 'root'], acts: { 'rfiles.read': { size: 900_000, binary: false, text: 'a' }, 'rfiles.stat': { name: 'syslog.1', type: 'file', size: 900_000, mtime: 5, mime: 'text/plain', path: '/var/log/syslog.1' } } });
  expect(screen.queryByRole('button', { name: 'Look at it in Files' })).toBeNull();
  const before = view.link.ran.length;
  await click('Look into it');
  expect(await within(await screen.findByRole('dialog')).findByPlaceholderText('Find in this text')).toBeTruthy();
  const asked = view.link.ran.slice(before).map(({ id }) => id).filter((id) => id.includes('files.'));
  expect([asked.includes('rfiles.read'), asked.filter((id) => id.startsWith('files.'))]).toEqual([true, []]);
});

it('on a phone the find field keeps the page over the bars of the app, as the text does', async () => {
  agent(PHONE);
  useLayout(390);
  await openPage();
  await settle(async () => { editorOf().contentDOM.focus(); });
  await click('Find in this file');
  const field = await screen.findByRole('textbox', { name: 'Find' });
  await settle(async () => { field.focus(); });
  await flush(400);                                       // longer than the page believes that he has stopped
  expect(document.activeElement).toBe(field);
  expect(document.querySelector('[data-covers]')).not.toBeNull();
});

it('the switches of the search stand there again when one of them is on', async () => {
  useLayout();
  await openPage();
  await click(/^Find in this file/);
  await click('Replace and more');
  await click('Regular expression');
  await click('Close');
  await click(/^Find in this file/);
  expect((await screen.findByRole('button', { name: 'Regular expression' })).getAttribute('aria-pressed')).toBe('true');
});

it('an emptied find field leaves nothing marked of what it had found', async () => {
  useLayout();
  await openPage({ disk: new FakeDisk({ [AT]: 'one two one\n' }) });
  await click(/^Find in this file/);
  const look = async (value: string) => { await settle(async () => { fireEvent.change(screen.getByRole('textbox', { name: 'Find' }), { target: { value } }); }); };
  await look('two');
  await look('t');
  expect(editorOf().state.selection.main.empty).toBe(false);
  await look('');
  expect(editorOf().state.selection.main.empty).toBe(true);
});

it('on a phone "Next change" does not put the cursor into the text, which would bring the keyboard up', async () => {
  agent(PHONE);
  useLayout(390);
  const view = await openPage({ disk: new FakeDisk({ [AT]: 'a\nb\n' }) });
  await type('mine ');
  view.disk.write(AT, 'a\nc\n');
  await view.tells();
  await click('Compare');
  await settle(async () => { editorOf().contentDOM.blur(); });
  await click('Next change');
  expect(document.activeElement).not.toBe(editorOf().contentDOM);
});

it('what stands in the field "Replace with" is what comes into the text, also after Ctrl F with something else marked', async () => {
  useLayout();
  await openPage({ disk: new FakeDisk({ [AT]: 'one two one\n' }) });
  await settle(async () => { editorOf().dispatch({ selection: { anchor: 0, head: 3 } }); });
  await click(/^Find in this file/);
  await click('Replace and more');
  const field = (name: string) => screen.getByRole<HTMLInputElement>('textbox', { name });
  await settle(async () => { fireEvent.change(field('Replace with'), { target: { value: 'new' } }); });
  await settle(async () => { editorOf().focus(); editorOf().dispatch({ selection: { anchor: 4, head: 7 } }); });
  await press('f', { ctrlKey: true }, editorOf().contentDOM);
  await flush(20);
  // The whole word is marked in the field: what he types next takes its place.
  expect([field('Find').value, field('Find').selectionStart, field('Find').selectionEnd, field('Replace with').value]).toEqual(['two', 0, 3, 'new']);
  await click('Replace');
  expect(editorOf().state.doc.toString()).toBe('one new one\n');
});

it('an expression that never comes to an end is tried beside the page, never in it, and says so', async () => {
  useLayout();
  const ENDLESS = '(\\w+\\s?)+$';
  const tried: string[] = [];
  let ended = 0;
  vi.stubGlobal('Worker', class {
    onmessage: (() => void) | null = null;
    postMessage({ source }: { source: string }) { tried.push(source); if (source !== ENDLESS) setTimeout(() => this.onmessage?.(), 1); }
    terminate() { ended += 1; }
  });
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:', revokeObjectURL: () => {} }));
  try {
    await openPage({ disk: new FakeDisk({ [AT]: 'one two one\n' }) });
    await click(/^Find in this file/);
    await click('Replace and more');
    await click('Regular expression');
    const look = async (value: string) => { await settle(async () => { fireEvent.change(screen.getByRole('textbox', { name: 'Find' }), { target: { value } }); }); };
    const next = () => screen.getByRole<HTMLButtonElement>('button', { name: 'Next' }).disabled;
    await look('o.e');
    expect(await screen.findByText('1 of 2')).toBeTruthy();
    const marked = editorOf().state.selection.main;
    await look(ENDLESS);
    expect([getSearchQuery(editorOf().state).search, getSearchQuery(editorOf().state).valid]).toEqual([ENDLESS, false]);        // held back while it is tried
    expect(await screen.findByText('Too slow', {}, { timeout: 5000 })).toBeTruthy();
    // It may stand in the editor, but nothing there may run it: not the marks, not F3, and not after a change of what comes in its place.
    await settle(async () => { fireEvent.change(screen.getByRole('textbox', { name: 'Replace with' }), { target: { value: 'x' } }); });
    const held = getSearchQuery(editorOf().state);
    expect([held.search, held.replace, held.valid, next(), editorOf().state.selection.main.eq(marked)]).toEqual([ENDLESS, 'x', false, true, true]);
    await look('t.o');
    expect(await screen.findByText('1 of 1')).toBeTruthy();
    // Only the one that did not answer is ended; one that has answered takes the next text.
    expect([tried, ended, next()]).toEqual([['o.e', ENDLESS, 't.o'], 1, false]);
  } finally { vi.unstubAllGlobals(); }
});

it('two fingers that end at the size at which they began leave the type at that size', async () => {
  agent(PHONE);
  useLayout(390);
  const { desk } = await openPage();
  await settle(async () => { desk.set({ font: 20 }); });
  const box = editorOf().dom.parentElement!;
  const size = () => box.style.getPropertyValue('--code-size');
  const two = async (kind: string, apart: number) => {
    const touches = apart ? [0, apart].map((x) => ({ clientX: x, clientY: 0 })) : [];
    await settle(async () => { box.dispatchEvent(Object.assign(new Event(kind, { bubbles: true, cancelable: true }), { touches })); });
  };
  vi.spyOn(window, 'getComputedStyle').mockReturnValue({ fontSize: '20px' } as CSSStyleDeclaration);
  await two('touchstart', 100); await two('touchmove', 140); await two('touchmove', 101); await two('touchend', 0);
  expect([size(), desk.kept.font]).toEqual(['20px', 20]);
  await two('touchstart', 100); await two('touchmove', 120); await two('touchend', 0);
  expect([size(), desk.kept.font]).toEqual(['24px', 24]);
});

it.each(['Look into it', 'Download'])('[%s] whose part of the app does not come says so, and the page stays', async (name) => {
  useLayout();
  vi.doMock('./LookInto.tsx', () => { throw new Error('no connection'); });
  vi.doMock('../../files/download.ts', () => { throw new Error('no connection'); });
  vi.spyOn(console, 'error').mockImplementation(() => {});
  await openPage({ path: [BIG], acts: { 'code.open': refusedAs('large') } });
  await click(name);
  expect(await screen.findByText('This part of the app did not load. Try it again when the connection is back.')).toBeTruthy();
  expect(screen.getByText(/^data\.json has 14 MB/)).toBeTruthy();
  vi.doUnmock('./LookInto.tsx');
  vi.doUnmock('../../files/download.ts');
});

it('a very long name is cut in the middle in the line above the text, which would else take the place of the text', async () => {
  useLayout();
  const long = `${PROJECT.root}/${'a'.repeat(100)}.ts`;
  const view = await openPage({ path: [long], disk: new FakeDisk({ [long]: 'a\n' }) });
  view.disk.files.delete(long);
  await view.tells();
  await waitFor(() => expect(screen.getByRole('alert').textContent).toContain(`${'a'.repeat(36)}…${'a'.repeat(13)}.ts is gone on mercy.`));
});

it('while he compares, long lines are broken on a computer too, so that neither a text nor its answer runs out of the window', async () => {
  useLayout();
  const view = await openPage({ disk: new FakeDisk({ [AT]: 'a\nb\n' }) });
  const broken = () => editorOf().contentDOM.classList.contains('cm-lineWrapping');
  await type('mine ');
  view.disk.write(AT, 'a\nc\n');
  await view.tells();
  const was = broken();
  await click('Compare');
  const comparing = broken();
  await click('Go on writing');
  expect([was, comparing, broken()]).toEqual([false, true, false]);
});

it('while he compares, a change of the line ends is named, because no colour shows it and Save mine would undo it', async () => {
  useLayout();
  const view = await openPage({ disk: new FakeDisk({ [AT]: 'a\nb\n' }) });
  await type('mine ');
  view.disk.write(AT, 'a\r\nb\r\n');
  await view.tells();
  await click('Compare');
  expect(screen.getByRole('group', { name: /yours and that of mercy/ }).textContent).toContain('The two also differ in its line ends (LF before, CRLF now); Save mine keeps yours.');
});

it('while he compares, a file that cannot be read any more says so', async () => {
  useLayout();
  const view = await openPage({ disk: new FakeDisk({ [AT]: 'a\nb\n' }) });
  await type('mine ');
  view.disk.write(AT, 'a\nc\n');
  await view.tells();
  await click('Compare');
  view.disk.refuse = new VpcError('refused', 'It has no text any more.', { reason: 'binary' });
  await settle(async () => { view.link.tell('code_files', { rows: [{ path: AT, sha256: '', size: 1, mtime: 2 }] }); });
  await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('cannot be read on mercy any more. It has no text any more.'));
  expect(editorOf().state.doc.toString()).toBe('mine a\nb\n');
});

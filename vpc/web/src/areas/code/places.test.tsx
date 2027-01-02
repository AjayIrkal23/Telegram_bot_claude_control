import { undo } from '@codemirror/commands';
import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { FakeEmulator, FakeWire, row, useFakes } from '../terminal/testing/fakes.ts';
import { AT, FakeDisk, PROJECT } from './testing/disk.ts';
import { agent, editorOf, openPage, PHONE, press, type, useLayout } from './testing/page.tsx';
import { files, OLD_APP } from './testing/project.ts';
import { closeDesks } from './work/desk.ts';

/** What he taps comes in front, whatever stood there before: a terminal, a difference, or the other one of two files. */
vi.mock('../terminal/emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); useLayout(); });
afterEach(() => { closeDesks(); agent(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const click = (target: Element) => settle(async () => { fireEvent.click(target); });
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const at = (name: string) => `${PROJECT.root}/${name}`;
const DIFF = { 'code.diff': { old: OLD_APP, new: files()[AT] } };
const ticket = { 'term.attach': { ticket: 'T' } };
const shells = { terms: { rows: [row('t1', { title: 'build', folder: at('src') })] } };
const difference = () => screen.queryByRole('region', { name: /^What changed in/ });
const entries = () => screen.getAllByRole('treeitem');
const phone = () => { agent(PHONE); useLayout(390); };

describe('on a phone', () => {
  it('a file that he picks from the open ones takes the place of the terminal', async () => {
    phone();
    const view = await openPage({ topics: shells, acts: ticket });
    await settle(async () => { await view.desk.arrive(at('src/guard.py'), { folder: false }); });
    await click(screen.getByRole('tab', { name: 'Terminal' }));
    await waitFor(() => expect(FakeWire.all).toHaveLength(1));
    await click(within(document.querySelector<HTMLElement>('[data-room]')!).getByRole('button', { name: 'Files' }));
    await click(within(await screen.findByRole('dialog')).getByRole('tab', { name: 'app.ts' }));
    expect(screen.getByRole('tab', { name: 'Code' }).getAttribute('aria-selected')).toBe('true');
    expect(editorOf(/^app\.ts/).contentDOM.closest('[hidden]')).toBeNull();
  });

  it('a PC that gives no terminal any more brings the text back, not an empty page', async () => {
    phone();
    const view = await openPage({ topics: shells, acts: ticket });
    await click(screen.getByRole('tab', { name: 'Terminal' }));
    await waitFor(() => expect(FakeWire.all).toHaveLength(1));
    await settle(async () => view.link.set({ actions: new Map([...view.link.get().actions].filter(([id]) => id !== 'term.new')) }));
    expect(editorOf().contentDOM.closest('[hidden]')).toBeNull();
  });

  it('turned upright with two files side by side: the one that its head names is the one that he sees', async () => {
    phone();
    const view = await openPage();
    await settle(async () => { view.desk.openBeside(at('src/guard.py')); });
    await waitFor(() => expect(button(/^guard\.py: files, search and changes$/)).toBeTruthy());
    expect(screen.getAllByRole('textbox', { name: /on mercy$/ }).map((one) => one.getAttribute('aria-label'))).toEqual(['guard.py on mercy']);
  });

  it('"Go to line" names only what the keys of a phone can write, and takes the point that they have', async () => {
    phone();
    await openPage();
    await click(button('More'));
    await click(screen.getByText('Go to line'));
    const field = screen.getByLabelText(/^Line, 1 to/) as HTMLInputElement;
    expect(field.placeholder).not.toContain(':');
    fireEvent.change(field, { target: { value: '11.7' } });
    await click(button('Go'));
    await waitFor(() => { const { state } = editorOf(); expect(state.selection.main.head - state.doc.line(11).from).toBe(6); });
  });
});

describe('a difference is open', () => {
  const opened = async () => {
    const view = await openPage({ acts: DIFF });
    await click(await screen.findByRole('tab', { name: 'Changes 5' }));
    await click(screen.getAllByRole('option').find((one) => one.textContent?.startsWith('guard.py'))!);
    await waitFor(() => expect(difference()).toBeTruthy());
    return view;
  };

  it('a tap on the tab of the file that was in front shows that file', async () => {
    await opened();
    await click(screen.getByRole('tab', { name: 'app.ts' }));
    expect(difference()).toBeNull();
    expect(editorOf(/^app\.ts/)).toBeTruthy();
  });

  it('"Open beside" shows both files', async () => {
    await opened();
    await click(screen.getByRole('tab', { name: 'Files' }));
    await waitFor(() => expect(entries().some((one) => one.textContent?.startsWith('README.md'))).toBe(true));
    fireEvent.contextMenu(entries().find((one) => one.textContent?.startsWith('README.md'))!.firstElementChild!);
    await click(await screen.findByText('Open beside'));
    await waitFor(() => expect(screen.getAllByRole('textbox', { name: /on mercy$/ })).toHaveLength(2));
    expect(difference()).toBeNull();
  });
});

it('"Terminal here" opens one, in that folder, also when none stands in the project', async () => {
  let made: (answer: { id: string }) => void = () => {};
  const view = await openPage({ topics: { terms: { rows: [] } }, acts: { ...ticket, 'term.new': () => new Promise((done) => { made = done; }) } });
  await waitFor(() => expect(screen.getAllByRole('treeitem').length).toBeGreaterThan(8));
  fireEvent.contextMenu(screen.getAllByRole('treeitem').find((one) => one.querySelector('.name')?.textContent === 'tests')!.firstElementChild!);
  await click(await screen.findByText('Terminal here'));
  const asked = () => view.link.ran.filter(({ id }) => id === 'term.new').map(({ args }) => args.folder);
  await waitFor(() => expect(asked()).toEqual([at('tests')]));
  await screen.findByRole('region', { name: 'Terminal of face_detect' });
  await settle(async () => { await new Promise((done) => { setTimeout(done, 50); }); });
  await settle(async () => made({ id: 't9' }));
  await waitFor(() => expect(FakeWire.all).toHaveLength(1));
  expect(asked()).toEqual([at('tests')]);
});

it('"Open beside" is not offered for the only file that is open: there is nothing to stand beside', async () => {
  const view = await openPage();
  const entry = async (name: string) => {
    fireEvent.contextMenu(screen.getAllByRole('treeitem').find((one) => one.querySelector('.name')?.textContent === name)!.firstElementChild!);
    await screen.findByText('Copy the path');
  };
  await waitFor(() => expect(screen.getAllByRole('treeitem').some((one) => one.querySelector('.name')?.textContent === 'app.ts')).toBe(true));
  await entry('app.ts');
  expect(screen.queryByText('Open beside')).toBeNull();
  await click(screen.getByRole('button', { name: 'Close' }));
  await settle(async () => { await view.desk.arrive(at('README.md'), { folder: false }); });
  await entry('app.ts');
  expect(screen.getByText('Open beside')).toBeTruthy();
});

it('a file that is indented by three spaces says so, and can go back to them', async () => {
  const path = '/tmp/three.txt';
  await openPage({ disk: new FakeDisk({ [path]: 'if a:\n   b\n   if c:\n      d\n' }), path: [path] });
  await click(button('More'));
  expect(screen.getByText('Indentation').closest('button')?.textContent).toContain('3 spaces');
});

it('a file that he tapped without a connection is read when the connection is there again', async () => {
  const view = await openPage();
  view.disk.away = true;
  await settle(async () => view.link.set({ state: 'offline' }));
  await settle(async () => { await view.desk.arrive(at('src/guard.py'), { folder: false }); });
  expect(screen.getByText('mercy is not connected.')).toBeTruthy();
  view.disk.away = false;
  await settle(async () => view.link.set({ state: 'ready' }));
  await waitFor(() => expect(editorOf(/^guard\.py/).state.doc.toString()).toBe(files()[at('src/guard.py')]));
});

describe('the line about the saving', () => {
  const states = () => screen.getAllByRole('status').map((one) => one.textContent);
  const refused = (code: string, msg: string) => openPage({ acts: { 'code.save': () => { throw new VpcError(code, msg); } } });

  it('no longer says that the PC does not answer when it answers again', async () => {
    const view = await refused('offline', '');
    await type('mine ');
    await click(button('Save'));
    await waitFor(() => expect(states()).toContain('Not saved: mercy does not answer.'));
    await settle(async () => view.link.set({ state: 'offline' }));
    await settle(async () => view.link.set({ state: 'ready' }));
    await waitFor(() => expect(states()).toContain('Not saved'));
  });

  it('names no fault any more when he has taken back what could not be saved', async () => {
    await refused('failed', 'The disk is full.');
    await type('x');
    await click(button('Save'));
    await waitFor(() => expect(states()).toContain('Not saved: The disk is full.'));
    await settle(async () => { undo(editorOf()); });
    await waitFor(() => expect(states()).toContain('Saved'));
  });
});

it('with two files side by side the tabs of both are brought into view, not only the chosen one', async () => {
  const seen: string[] = [];
  vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function (this: Element) { seen.push(this.textContent ?? ''); });
  const view = await openPage();
  await settle(async () => { view.desk.openBeside(at('src/guard.py')); });
  await waitFor(() => expect(screen.getByRole('tab', { name: 'guard.py' })).toBeTruthy());
  seen.length = 0;
  await click(screen.getByRole('tab', { name: 'app.ts' }));
  await waitFor(() => expect(seen).toContain('guard.py'));
});

it('a PC without a project says so, instead of an empty page', async () => {
  await openPage({ path: [], acts: { 'term.folders': { home: '/home/mercy', recent: [], projects: [] } } });
  expect(await screen.findByText('There is no project on mercy yet.')).toBeTruthy();
});

it('Ctrl P without a project offers the projects: a key that is listed is never dead', async () => {
  const disk = Object.assign(new FakeDisk({ '/tmp/notes.txt': 'one\n' }), { project: null as unknown as typeof PROJECT });
  await openPage({ disk, path: ['/tmp/notes.txt'] });
  await press('p', { ctrlKey: true });
  expect(within(await screen.findByRole('dialog')).getByText('Projects on mercy')).toBeTruthy();
});

it('the PC cannot list its terminals: it says why, instead of loading for ever', async () => {
  await openPage({ topics: { terms: new VpcError('failed', 'tmux does not start.') }, acts: ticket });
  await press('`', { ctrlKey: true });
  expect(await screen.findByText('tmux does not start.')).toBeTruthy();
});

import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { currentPath } from '../../core/state/nav.ts';
import { FakeEmulator, FakeWire, row, useFakes } from '../terminal/testing/fakes.ts';
import { pageKey } from './hooks/usePage.ts';
import { AT, FakeDisk, PROJECT } from './testing/disk.ts';
import { agent, APPLE, editorOf, flush, openPage, PHONE, press, type, useLayout } from './testing/page.tsx';
import { files } from './testing/project.ts';
import { closeDesks } from './work/desk.ts';

vi.mock('../terminal/emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); useLayout(); });
afterEach(() => { closeDesks(); agent(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const click = (target: Element) => settle(async () => { fireEvent.click(target); });
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const at = (name: string) => `${PROJECT.root}/${name}`;
const kept = () => JSON.parse(localStorage.getItem('vpc-code:mercy') ?? '{}');
const shells = { terms: { rows: [row('t1', { title: 'build', folder: at('src') }), row('t2', { title: 'elsewhere', folder: '/etc' }), row('t3', { title: 'theirs', folder: PROJECT.root, root: true })] }, claude: { rows: [{ key: '0123456789', label: 'x', folder: PROJECT.root, dead: false }] } };
const ticket = { 'term.attach': { ticket: 'T' } };

describe('the terminal of the project', () => {
  it('takes the one that stands there, with Claude\'s session beside it, and keeps it when the file changes', async () => {
    const view = await openPage({ topics: shells, acts: ticket });
    await press('`', { ctrlKey: true });
    await waitFor(() => expect(FakeWire.all).toHaveLength(1));
    const tabs = within(screen.getByRole('tablist', { name: 'Open in face_detect' })).getAllByRole('tab');
    expect(tabs.map((tab) => tab.textContent)).toEqual(['build', 'Claude']);          // none of another folder, none of root
    expect(view.link.ran.some(({ id }) => id === 'term.new')).toBe(false);
    await settle(async () => { FakeWire.all[0].say({ t: 'ok', id: 't1', title: 'build', root: false }); FakeWire.all[0].print('hello'); });
    await settle(async () => { await view.desk.arrive(at('src/guard.py'), { folder: false }); });
    expect([FakeWire.all.length, FakeEmulator.all[0].text, FakeEmulator.all[0].gone]).toEqual([1, 'hello', false]);
    await press('`', { ctrlKey: true }, document.body);
    await press('`', { ctrlKey: true }, document.body);
    expect([FakeWire.all.length, kept().terminal]).toEqual([1, true]);
    await click(button('Put it at the right'));
    expect(kept().way).toBe('beside');
  });

  it('opens one in the folder of the project when none stands there', async () => {
    const view = await openPage({ topics: { terms: { rows: [row('t2', { folder: '/etc' })] } }, acts: { ...ticket, 'term.new': { id: 't9' } } });
    await click(button('Terminal, Ctrl `'));
    await waitFor(() => expect(view.link.ran.filter(({ id }) => id === 'term.new').map(({ args }) => args.folder)).toEqual([PROJECT.root]));
    await waitFor(() => expect(view.link.ran.find(({ id }) => id === 'term.attach')?.args.id).toBe('t9'));
  });

  it('that did not load without a connection says so; the texts stay, and the next tap tries again', async () => {
    vi.doMock('./terminal/Beside.tsx', () => { throw new Error('no connection'); });
    await openPage({ topics: shells, acts: ticket });
    await type('mine ');
    await click(button('Terminal, Ctrl `'));
    expect(await screen.findByText('This part of the app did not load. Try it again when the connection is back.')).toBeTruthy();
    expect([editorOf().state.doc.toString().startsWith('mine '), kept().terminal]).toEqual([true, false]);
    vi.doUnmock('./terminal/Beside.tsx');
    await click(button('Terminal, Ctrl `'));
    await waitFor(() => expect(FakeWire.all).toHaveLength(1));
  });

  it('a path in its output opens here, at the line', async () => {
    const view = await openPage({ topics: shells, acts: { ...ticket, 'files.stat': { path: at('src/guard.py'), type: 'file', size: 9 } } });
    await press('`', { ctrlKey: true });
    await waitFor(() => expect(FakeEmulator.all).toHaveLength(1));
    await settle(async () => { FakeEmulator.all[0].need.on.path({ from: 0, to: 9, path: at('src/guard.py'), line: 9, column: 7 }); });
    await click(await screen.findByRole('button', { name: /Open in the editor/ }));
    await waitFor(() => expect(view.desk.active?.path).toBe(at('src/guard.py')));
    await waitFor(() => { const { state } = editorOf(/^guard/); expect(state.selection.main.head - state.doc.line(9).from).toBe(6); });
    expect(currentPath()).toEqual(['mercy', 'files', 'code', AT]);                      // the page stays, so its terminal does
  });
});

describe('the room', () => {
  it('edges are drawn with the arrow keys too, and stay where he put them', async () => {
    await openPage();
    const edge = screen.getByRole('separator', { name: 'Width of the files' });
    await press('ArrowRight', {}, edge);
    await press('ArrowRight', {}, edge);
    expect([kept().tree, edge.getAttribute('aria-valuenow')]).toEqual([18, '18']);
    for (let i = 0; i < 40; i += 1) await press('ArrowLeft', {}, edge);
    expect(kept().tree).toBe(10);
    await press('Home', {}, edge);
    expect(kept().tree).toBe(16);
  });

  it('with less than a computer\'s width the terminal lies below the text, also when he last had it at the right', async () => {
    useLayout(700);
    const view = await openPage({ topics: shells, acts: ticket });
    await settle(async () => { view.desk.set({ terminal: true, way: 'beside' }); });
    expect((await screen.findByRole('separator', { name: 'Size of the Terminal' })).getAttribute('aria-orientation')).toBe('horizontal');
    expect(await screen.findByRole('button', { name: 'Hide the Terminal' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Put it / })).toBeNull();
    expect(kept().way).toBe('beside');                               // on a wide screen it stands where he had it
  });

  it('while a file is on its way, a phone says that it opens, not that none is open', async () => {
    agent(PHONE);
    useLayout(390);
    const disk = new FakeDisk(files());
    const view = await openPage({ disk, acts: { 'code.open': ({ path }: { path: string }) => (path === AT ? disk.open(path) : new Promise(() => {})) } });
    await settle(async () => { view.desk.remove(view.desk.active!); });
    await settle(async () => { void view.desk.arrive(at('src/guard.py')); });
    expect(screen.getByText('Opening')).toBeTruthy();
    expect(screen.queryByText('No file is open')).toBeNull();
  });

  it('a PC that does not answer is named in the head of a phone, where the keyboard leaves nothing else of the app', async () => {
    agent(PHONE);
    useLayout(390);
    const view = await openPage();
    await settle(async () => view.link.set({ state: 'offline' }));
    expect(screen.getByText('mercy does not answer')).toBeTruthy();
    await type('mine ');
    expect(screen.getByText('Not saved. mercy does not answer')).toBeTruthy();
  });

  it('a file of no project: the button at the left brings the projects to choose from, it is never dead', async () => {
    const disk = Object.assign(new FakeDisk({ '/tmp/notes.txt': 'one\n' }), { project: null as unknown as typeof PROJECT });
    await openPage({ disk, path: ['/tmp/notes.txt'] });
    expect(button('Files, search and changes').getAttribute('aria-pressed')).toBeNull();
    await click(button('Files, search and changes'));
    expect(within(await screen.findByRole('dialog')).getByText('Projects on mercy')).toBeTruthy();
  });

  it('two files side by side: Save and Find belong to the one he works in', async () => {
    const view = await openPage();
    await settle(async () => { view.desk.openBeside(at('src/guard.py')); });
    await waitFor(() => expect(screen.getAllByRole('textbox', { name: /on mercy$/ })).toHaveLength(2));
    await type('# mine\n', editorOf(/^guard/));
    await settle(async () => view.desk.enter(view.desk.second!));
    await click(button('Save'));
    await waitFor(() => expect(view.disk.asked.map(({ path }) => path)).toEqual([at('src/guard.py')]));
    await click(button('One file again'));
    expect(screen.getAllByRole('textbox', { name: /on mercy$/ })).toHaveLength(1);
  });

  it('an iPhone does not enlarge the page when the text gets the cursor, but only as long as the editor is open', async () => {
    const meta = Object.assign(document.createElement('meta'), { name: 'viewport', content: 'width=device-width' });
    document.head.append(meta);
    agent(APPLE);
    const view = await openPage();
    expect(meta.content).toBe('width=device-width, maximum-scale=1');
    view.unmount();
    expect(meta.content).toBe('width=device-width');
    meta.remove();
  });

  it('on a phone: one thing at a time, the signs only while he types, everything of the project behind the name', async () => {
    agent(PHONE);
    useLayout(390);
    const view = await openPage({ topics: shells, acts: ticket });
    expect(screen.queryByRole('toolbar', { name: 'Signs' })).toBeNull();
    const content = editorOf().contentDOM;
    await settle(async () => { fireEvent.focus(content); });
    expect(document.querySelector('[data-covers]')).not.toBeNull();
    await settle(async () => { fireEvent.click(within(screen.getByRole('toolbar', { name: 'Signs' })).getByRole('button', { name: '{' })); });
    expect(editorOf().state.doc.toString().startsWith('{import')).toBe(true);           // before a word a bracket stays alone
    await settle(async () => { fireEvent.blur(content); });
    expect(document.querySelector('[data-covers]')).not.toBeNull();                     // a moment longer, or a tap would miss its button
    await flush(300);
    expect(document.querySelector('[data-covers]')).toBeNull();
    const foot = within(screen.getByRole('toolbar', { name: 'Views of the project' }));      // the bar at the foot: a short message stands above it
    expect([foot.getByRole('button', { name: 'Files' }), foot.getByRole('tab', { name: 'Code' })]).toHaveLength(2);
    await click(screen.getByRole('tab', { name: 'Terminal' }));
    await waitFor(() => expect(FakeWire.all).toHaveLength(1));
    await click(screen.getByRole('tab', { name: 'Code' }));
    expect([FakeWire.all.length, view.desk.active?.dirty]).toEqual([1, true]);
    await click(button(/^app\.ts: files, search and changes$/));
    expect(within(await screen.findByRole('dialog')).getByRole('tab', { name: 'Search' })).toBeTruthy();
  });
});

describe('what the page says', () => {
  it('no draft of a file with a secret, and why', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'], shouldAdvanceTime: true });
    const disk = new FakeDisk();
    disk.write(AT, 'A=1\n', { secret: true });
    const view = await openPage({ disk });
    await type('B=2\n');
    await settle(async () => { await vi.advanceTimersByTimeAsync(2100); });
    expect(screen.getByText('Not saved. No draft: this file holds a secret')).toBeTruthy();
    expect(view.drafts.kept.size).toBe(0);
    await settle(async () => view.link.set({ state: 'offline' }));
    expect(screen.getByText('Not saved. No draft: this file holds a secret')).toBeTruthy();          // why nothing is kept matters most now
    vi.useRealTimers();
  });

  it('locked: the unlock, and nothing of a file', async () => {
    const view = await openPage({ unlocked: false });
    await waitFor(() => expect(screen.getByText('mercy is locked.')).toBeTruthy());
    expect(view.link.ran.some(({ id }) => id.startsWith('code.'))).toBe(false);
  });

  it('clears the drafts when he wants it, not what is open', async () => {
    const view = await openPage();
    await type('mine ');
    await settle(async () => { view.desk.drafts.now(); });
    expect(view.drafts.kept.size).toBe(1);
    await click(button('More'));
    await click(screen.getByText('Clear drafts'));
    await waitFor(() => expect(view.drafts.kept.size).toBe(0));
    expect(view.desk.active?.dirty).toBe(true);
  });

  it('a PC with Windows: its own words and paths, and nothing that it does not have', async () => {
    const root = 'C:\\Users\\x\\code';
    const disk = Object.assign(new FakeDisk({ [`${root}\\src\\app.ts`]: 'one\n' }), { project: { root, name: 'code', git: false } });
    const view = await openPage({ system: 'windows', disk, path: [`${root}\\src\\app.ts`], acts: { 'files.list': ({ path }: any) => ({ entries: path === root ? [{ name: 'src', type: 'dir', size: 0 }] : [{ name: 'app.ts', type: 'file', size: 1 }], total: 1 }) }, topics: { git: undefined } });
    await waitFor(() => expect(screen.getAllByRole('treeitem').map((one) => one.textContent)).toEqual(['src', 'app.ts']));
    expect(button('PowerShell, Ctrl `')).toBeTruthy();
    await click(button('More'));
    await click(screen.getByText('Keys'));
    expect(screen.getByText('PowerShell on and off')).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/\bTerminal\b|As root|Super/);
    await settle(async () => view.link.set({ actions: new Map([...view.link.get().actions].filter(([id]) => !['term.new', 'files.trash', 'files.rename'].includes(id))) }));
    expect(screen.queryByRole('button', { name: 'PowerShell, Ctrl `' })).toBeNull();
  });

  it('twelve files with changes: one has to be saved first', async () => {
    const view = await openPage({ disk: new FakeDisk(Object.fromEntries(Array.from({ length: 13 }, (_, i) => [at(`f${i}.ts`), `${i}`]))), path: [at('f0.ts')] });
    for (let i = 0; i < 12; i += 1) { await settle(async () => { await view.desk.arrive(at(`f${i}.ts`), { folder: false }); }); await type('x', editorOf(new RegExp(`^f${i}\\.ts`))); }
    await settle(async () => { await view.desk.arrive(at('f12.ts'), { folder: false }); });
    expect(await screen.findByText('Twelve files are open, all with changes. Save or close one first.')).toBeTruthy();
    expect(view.desk.files).toHaveLength(12);
  });

  it('the PC does not answer: he goes on writing', async () => {
    const view = await openPage({ acts: { 'code.save': () => { throw new VpcError('offline', ''); } } });
    await settle(async () => view.link.set({ state: 'offline' }));
    await type('mine ');
    await click(button('Save'));
    await waitFor(() => expect(screen.getByText('Not saved: mercy does not answer.')).toBeTruthy());
    expect(editorOf().state.doc.toString().startsWith('mine ')).toBe(true);
  });
});

it('the keys of the page, and no other', () => {
  const key = (name: string, more = {}) => pageKey({ key: name, code: name === '`' ? 'Backquote' : `Key${name.toUpperCase()}`, ctrlKey: true, metaKey: false, shiftKey: false, altKey: false, ...more });
  expect(['s', 'f', 'p', 'g', '`', 'k', 'c', 'z', 'w'].map((name) => key(name))).toEqual(['save', 'find', 'names', 'line', 'terminal', null, null, null, null]);
  expect([key('F', { shiftKey: true }), key('F3', { ctrlKey: false }), key('F3', { ctrlKey: false, shiftKey: true }), key('s', { ctrlKey: false }), key('s', { ctrlKey: false, metaKey: true }), key('p', { altKey: true }), key('S', { shiftKey: true })])
    .toEqual(['search', 'next', 'previous', null, 'save', null, null]);
});

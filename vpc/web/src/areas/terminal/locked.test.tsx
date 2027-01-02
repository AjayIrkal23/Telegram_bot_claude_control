// After the lock nothing of a terminal is seen or copied before the next unlock (security.md 6): not through its cover, and by no button beside it.
import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderApp, renderArea } from '../../core/testing.tsx';
import { forgetTyped, remember } from './commands/commands.ts';
import area from './index.tsx';
import { NewSheet } from './list/NewSheet.tsx';
import { answers, FakeEmulator, FakeWire, row, useFakes } from './testing/fakes.ts';
import { agent, emulator, flush, open, PHONE, state, wire } from './testing/pane.tsx';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); forgetTyped(); });
afterEach(() => { agent(); vi.unstubAllGlobals(); });

const SECRET = 'TOKEN=abcdefgh';
const button = (name: string) => screen.getByRole('button', { name });

it('takes the picture away, and the button that copies it', async () => {
  const { link } = await open();
  await settle(async () => wire().print(SECRET));
  fireEvent.click(button('More'));
  expect(await screen.findByText('Copy screen')).toBeTruthy();
  await settle(async () => link.set({ unlocked: false }));
  expect(emulator().text).toBe('');
  expect(screen.queryByText('Copy screen')).toBeNull();
});

it('shows one that has ended again after the unlock, also when the unlock ran out while the PC was away', async () => {
  for (const away of [false, true]) {
    const { link, unmount } = await open();
    await settle(async () => { wire().print('AssertionError'); wire().say({ t: 'exit', status: 1 }); });
    if (away) await settle(async () => link.set({ state: 'offline', unlocked: false }));
    else await settle(async () => link.set({ unlocked: false }));
    expect(emulator().text).toBe('');
    expect(screen.queryByText(/You can still read it/)).toBeNull();
    const before = FakeWire.all.length;
    await settle(async () => link.set({ state: 'ready', unlocked: true }));
    await waitFor(() => expect(FakeWire.all).toHaveLength(before + 1));
    await flush();
    await settle(async () => { wire().say({ t: 'ok', id: 't11111111', title: 'build', root: false }); wire().print('AssertionError'); wire().say({ t: 'exit', status: 1 }); });
    expect(emulator().text).toBe('AssertionError');
    expect(screen.getByText(/It has ended with 1/)).toBeTruthy();
    unmount();
  }
});

it('says nothing of what ran there, once the list of the PC is gone too', async () => {
  const { link } = await open({ topics: { terms: { rows: [] } } });
  await state({ command: 'mysql', folder: '/home/mercy/geheim' });
  expect(screen.getByText('mysql · geheim')).toBeTruthy();
  await settle(async () => link.set({ unlocked: false }));
  expect([screen.queryByText('mysql · geheim'), screen.queryByText('build')]).toEqual([null, null]);
});

it('says that the PC is locked, also when the lock has taken the list with it', async () => {
  const { link } = await open();
  // A PC refuses its list behind the lock, and `core/net/topics.ts` forgets what it had: then nobody knows whose this terminal is.
  await settle(async () => { link.tell('terms', undefined); link.set({ unlocked: false }); });
  expect(screen.getByText('mercy is locked. What runs here goes on.')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Unlock mercy' })).toBeTruthy();
  await settle(async () => { link.tell('terms', { rows: [] }); link.set({ unlocked: true }); });
  expect(screen.queryByText('mercy is locked. What runs here goes on.')).toBeNull();
});

it('names the PC in the head without a dot behind it where nothing that runs is known', async () => {
  await open({ props: { named: true } });
  expect(screen.getByText('build').nextElementSibling?.textContent?.trim()).toBe('mercy');
});

// The fake PC keeps the last values of a topic behind its lock, as `core/net/topics.ts` does.
const HIDDEN = [
  row('t1', { title: 'geheim-build', command: 'geheimprog', folder: '/home/mercy/geheim_one' }),
  row('t2', { title: 'geheim-notes', folder: '/home/mercy/geheim_two' }),
  row('t3', { title: 'geheim-journal', root: true, folder: '/var/geheim', command: 'journalctl' }),
];
const FOUND = { home: '/home/mercy', recent: ['/home/mercy/geheim_recent'], projects: [{ name: 'geheim_project', path: '/home/mercy/geheim_project' }] };
const told = () => (document.body.innerHTML.match(/geheim[\w-]*/g) ?? []).length;
/** How often the terminals themselves say that the PC is locked, and how many Unlock they offer; the lines of the app around them have their own. */
const saidLocked = () => {
  const desk = within(document.querySelector<HTMLElement>('.desk')!);
  return [desk.getAllByText(/mercy is locked/).length, desk.getAllByRole('button', { name: 'Unlock mercy' }).length];
};

it('names no terminal in its list, tabs, bar and chooser after the lock, says so in both halves of a split, and names them again after the unlock', async () => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 1440);
  const { link } = renderApp(['mercy', 'terminal'], { areas: [area], topics: { terms: { rows: HIDDEN } }, act: answers({ 'term.folders': FOUND }) });
  fireEvent.click(await screen.findByRole('button', { name: 'List of all terminals' }, { timeout: 5000 }));
  fireEvent.click(screen.getByRole('button', { name: 'Split' }));
  await flush();
  expect(told()).toBeGreaterThan(0);
  await settle(async () => link.set({ unlocked: false }));
  expect(told()).toBe(0);
  expect(saidLocked()).toEqual([2, 2]);                                   // the terminal in front and the chooser beside it, and not the list too
  expect(screen.queryByText(/No terminal open/)).toBeNull();
  await settle(async () => link.set({ unlocked: true }));
  await flush();
  expect(screen.getByRole('tab', { name: /geheim-build/ })).toBeTruthy();
  vi.restoreAllMocks();
});

it('says it on each of two terminals of the PC side by side, and both are covered', async () => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 1440);
  const { link } = renderApp(['mercy', 'terminal'], { areas: [area], topics: { terms: { rows: HIDDEN.slice(0, 2) } }, act: answers({ 'term.folders': FOUND }) });
  fireEvent.click(await screen.findByRole('button', { name: 'Split' }, { timeout: 5000 }));
  await flush();
  expect(screen.getAllByRole('application')).toHaveLength(2);
  await settle(async () => link.set({ unlocked: false }));
  expect(saidLocked()).toEqual([2, 2]);
  expect(told()).toBe(0);
  vi.restoreAllMocks();
});

it('takes the folders out of a new terminal that he has open', async () => {
  const { link } = renderArea(<NewSheet root={false} onDone={() => {}} onClose={() => {}} />, { act: answers({ 'term.folders': FOUND }) });
  await screen.findByText('geheim_project');
  await settle(async () => link.set({ unlocked: false }));
  expect(told()).toBe(0);
  await settle(async () => link.set({ unlocked: true }));
  expect(screen.getByText('geheim_project')).toBeTruthy();
});

it('shows nothing of the terminal in a sheet that stands open at the lock: its folder, a link, a path', async () => {
  const sheets: [string, () => Promise<unknown>][] = [
    ['commands', async () => fireEvent.click(button('Commands'))],
    ['link', () => settle(async () => emulator().need.on.link('https://geheim.example/x'))],
    ['path', () => settle(async () => emulator().need.on.path({ from: 0, to: 27, path: '/home/mercy/geheim/app.ts' }))],
  ];
  for (const [name, show] of sheets) {
    const { link, unmount } = await open({ topics: { terms: { rows: [row('t11111111', { folder: '/home/mercy/geheim_one' })] } }, acts: { 'term.folders': FOUND } });
    await show();
    await flush();
    expect(told(), name).toBeGreaterThan(0);
    await settle(async () => link.set({ unlocked: false }));
    expect(told(), name).toBe(0);
    unmount();
  }
});

it('leaves the picture on view while the PC is only away', async () => {
  const { link } = await open();
  await settle(async () => wire().print('make: done'));
  await settle(async () => { link.set({ state: 'offline' }); wire().breaks(); });
  expect(emulator().text).toBe('make: done');
});

it('empties the history that is open, and reads it again after the unlock', async () => {
  let locked = false;
  const { link } = await open({ acts: { 'term.history': () => { if (locked) throw new VpcError('locked', 'mercy is locked.'); return { text: SECRET }; } } });
  fireEvent.click(button('History'));
  await screen.findByText(SECRET);
  locked = true;
  await settle(async () => link.set({ unlocked: false }));
  expect(screen.queryByText(SECRET)).toBeNull();
  expect((screen.queryByRole('button', { name: 'Copy all' }) as HTMLButtonElement | null)?.disabled ?? true).toBe(true);
  locked = false;
  await settle(async () => link.set({ unlocked: true }));
  await waitFor(() => expect(screen.getByText(SECRET)).toBeTruthy());
});

it('hides what a program put into the clipboard, and what he typed last', async () => {
  agent(PHONE);
  const { link } = await open();
  await settle(async () => emulator().need.on.copied(SECRET));
  expect(await screen.findByText(SECRET)).toBeTruthy();
  await settle(async () => link.set({ unlocked: false }));
  expect(screen.queryByText(SECRET)).toBeNull();
  remember('mercy', 'mysql -pgeheim');
  fireEvent.click(button('Saved commands'));
  await screen.findByText(/No commands saved/);
  expect(screen.queryByText('mysql -pgeheim')).toBeNull();
  await settle(async () => link.set({ unlocked: true }));
  expect(screen.getByText('mysql -pgeheim')).toBeTruthy();
});

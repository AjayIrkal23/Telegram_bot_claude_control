import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, expect, inject, test } from 'vitest';
import { openSearch } from './search/open.ts';
import { currentPath, replace } from './state/nav.ts';
import { DESKTOP_PAGES, systemOf, useSystem } from './system.ts';
import { renderApp, renderArea } from './testing.tsx';
import type { AreaDef } from './types/area.ts';

const [pc] = inject('registry').pcs;
const linux = systemOf({ ...pc, system: undefined }).path;
const windows = systemOf({ ...pc, system: 'windows' }).path;

afterEach(() => replace([]));

test('a path of Linux is taken apart and put together again', () => {
  expect(linux.parts('/home/x/a b')).toEqual([{ name: '/', path: '/' }, { name: 'home', path: '/home' }, { name: 'x', path: '/home/x' }, { name: 'a b', path: '/home/x/a b' }]);
  expect([linux.name('/home/x/a b'), linux.folder('/home/x/a b'), linux.folder('/home'), linux.folder('/'), linux.name('/')]).toEqual(['a b', '/home/x', '/', '/', '/']);
  expect([linux.join('/', 'home'), linux.join('/home/x', 'a b')]).toEqual(['/home', '/home/x/a b']);
  expect(['/', '/home', 'home', '~/x', 'C:\\Users', ''].map(linux.isAbsolute)).toEqual([true, true, false, false, false, false]);
  expect(linux.name('/a\\b')).toBe('a\\b');                    // there a backslash is a letter like any other
});

test('a path of Windows begins with its disk or with the server and its share', () => {
  expect(windows.parts('C:\\Users\\x')).toEqual([{ name: 'C:', path: 'C:\\' }, { name: 'Users', path: 'C:\\Users' }, { name: 'x', path: 'C:\\Users\\x' }]);
  expect(windows.parts('\\\\server\\share\\x')).toEqual([{ name: '\\\\server\\share', path: '\\\\server\\share\\' }, { name: 'x', path: '\\\\server\\share\\x' }]);
  expect([windows.folder('C:\\Users'), windows.folder('C:\\'), windows.folder('\\\\server\\share\\x')]).toEqual(['C:\\', 'C:\\', '\\\\server\\share\\']);
  expect([windows.join('C:\\', 'x'), windows.join('C:\\Users', 'x'), windows.join('\\\\server\\share\\', 'x')]).toEqual(['C:\\x', 'C:\\Users\\x', '\\\\server\\share\\x']);
  expect(windows.name('C:/Users/x')).toBe('x');
  expect(['C:\\', 'c:/x', '\\\\server\\share', 'C:x', '\\x', 'x', '/x'].map(windows.isAbsolute)).toEqual([true, true, true, false, false, false, false]);
});

test('what can be the name of a file differs', () => {
  const names = ['a b.txt', 'a:b', 'what?', 'x.', 'NUL', 'com1.txt', 'console', '..', '', 'a/b', 'ä'.repeat(128)];
  expect(names.filter(linux.validName)).toEqual(['a b.txt', 'a:b', 'what?', 'x.', 'NUL', 'com1.txt', 'console']);
  expect(names.filter(windows.validName)).toEqual(['a b.txt', 'console', 'ä'.repeat(128)]);
});

test('what the PC says of itself counts more than the list of PCs, and nothing means Linux', () => {
  function Words() { const { terminal, asRoot, root, superKey, pair } = useSystem(); return <p>{[terminal, asRoot, root, superKey, pair].join(', ')}</p>; }
  const { link } = renderArea(<Words />);
  expect(screen.getByText('Terminal, As root, root, Super, sudo vpc pair')).toBeTruthy();
  const ready = link.get().ready!;
  act(() => link.set({ ready: { ...ready, pc: { ...ready.pc, system: 'windows' } } }));
  expect(screen.getByText('PowerShell, As administrator, administrator, Windows, vpc pair')).toBeTruthy();
});

const area = (id: string, tab: AreaDef['tab'], more: Partial<AreaDef> = {}): AreaDef =>
  ({ id, tab, title: id, icon: () => null, order: 1, Page: ({ rest }) => <p>{`${id}: ${rest.join('|')}`}</p>, ...more });
const areas = [
  area('files', 'files'), area('code', 'files', { search: [{ label: 'Find in project', words: 'grep', path: ['files', 'code'] }] }), area('terminal', 'terminal', { title: 'Terminal' }),
  area('wifi', 'settings', { group: 'network', title: 'Wi-Fi' }), area('dock', 'settings', { group: 'desktop', title: 'Dock' }),
];
const WINDOWS = { system: 'windows' as const, pages: ['overview', 'terminal', 'files', 'wifi', 'paired', 'activity', 'app'], areas };

test('an area can have a page inside a tab', async () => {
  renderApp(['mercy', 'files', 'code', '/x'], { areas });
  expect(screen.getByText('code: /x')).toBeTruthy();
  await act(async () => replace(['mercy', 'files', '/x']));
  expect(screen.getByText('files: /x')).toBeTruthy();
});

test('a PC with Windows has PowerShell, and what it does not serve is nowhere', async () => {
  renderApp([], WINDOWS);
  const card = screen.getByText('mercy', { selector: 'b' }).closest('[data-pc]')!;
  expect([...card.querySelectorAll('button')].map((button) => button.textContent)).toEqual(expect.arrayContaining(['PowerShell', 'Files']));
  expect(card.textContent).not.toMatch(/Terminal|Screen(?!s)/);
  await act(async () => replace(['mercy', 'settings']));
  expect([...screen.getByRole('navigation').querySelectorAll('button')].map((button) => button.textContent)).toEqual(['Overview', 'PowerShell', 'Files', 'Settings']);
  expect(screen.getByRole('button', { name: 'Wi-Fi' })).toBeTruthy();
  expect(screen.queryByText('Dock')).toBeNull();
  await act(async () => replace(['mercy', 'settings', 'dock']));                // as `?view=dock` does
  expect(screen.getByText('There is no such page on mercy.')).toBeTruthy();
  await act(async () => replace(['mercy', 'screen']));
  expect(screen.getByText('There is no such page on mercy.')).toBeTruthy();
});

test.each([
  ['Linux', {}], ['Windows', WINDOWS],
  ['a PC without a desktop', { caps: { gnome: false }, pages: ['overview', 'paired', 'activity', 'app'], areas }],
])('the list of the PCs opens on %s whatever pages it names, and the search finds it', async (_, options) => {
  renderApp(['mercy', 'settings', 'pcs'], { areas, ...options });
  expect(screen.getByRole('heading', { name: 'Your PCs' })).toBeTruthy();
  expect(screen.queryByText(/There is no such page|has no desktop/)).toBeNull();
  await act(async () => replace(['mercy', 'settings']));
  act(openSearch);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'your pcs' } });
  fireEvent.submit(screen.getByRole('search'));
  expect(currentPath().slice(1)).toEqual(['settings', 'pcs']);
});

test('a PC without a desktop says so on each page that needs one, and they are the pages of the PC', () => {
  expect([...DESKTOP_PAGES].sort()).toEqual([...inject('registry').desktop].sort());
});

test('the search finds only what the PC has, by the name that it has there', async () => {
  renderApp([], WINDOWS);
  act(openSearch);
  const find = async (text: string) => {
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: text } });
    return (await screen.findAllByText(/./, { selector: '[data-cut] b, dialog p' })).map(({ textContent }) => textContent);
  };
  expect((await find('dock')).filter((label) => label === 'Dock')).toHaveLength(1);       // girni's: it serves everything
  expect(await find('terminal')).toEqual(expect.arrayContaining(['PowerShell', 'Terminal']));
  expect(await find('find in project')).toEqual(['Find in project', 'Find in project']);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'powershell' } });
  fireEvent.submit(screen.getByRole('search'));
  expect(currentPath()).toEqual(['mercy', 'terminal']);
});

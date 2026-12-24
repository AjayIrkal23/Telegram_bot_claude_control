import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { currentPath } from '../../core/state/nav.ts';
import { askedText, holdToConfirm, renderApp, typePin, type RenderAreaOptions } from '../../core/testing.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { diskOf, entry, HOME } from './testing/disk.ts';

/** "Terminal here" and "Copy path", of the folder on view, of a folder in the list and of a file. */
const written = vi.fn(async () => {});
beforeEach(() => {
  localStorage.clear();
  forgetPlaces();
  written.mockClear();
  vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { clipboard: { writeText: written } }));
});
afterEach(() => { vi.unstubAllGlobals(); });

const FOLDERS = { '/home/mercy': HOME, '/etc': [entry('ssh'), entry('hosts.conf', { owner: 'root' })], 'C:\\Users\\x': [entry('report.pdf')] };
const SIZE = { cols: 80, rows: 24 };
async function open(path: string[] = ['mercy', 'files'], more: Record<string, unknown> = {}, options: RenderAreaOptions = {}) {
  const disk = diskOf(FOLDERS, { 'term.new': { id: 't12345678' }, 'term.root.new': { id: 't87654321' }, ...more });
  const view = renderApp(path, { areas: [area], act: disk.answer, ...options });
  await screen.findByRole('button', { name: 'More about this folder' }, { timeout: 5000 });
  await settle(async () => {});
  return { ...view, disk };
}
const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);
const press = async (name: string) => settle(async () => { fireEvent.click(sheet().getByRole('button', { name })); });
const ofFolder = async () => { fireEvent.click(screen.getByRole('button', { name: 'More about this folder' })); await screen.findByRole('dialog'); };
async function of(...names: string[]) {
  for (const name of names) fireEvent.click(await screen.findByRole('checkbox', { name: `Select ${name}` }));
  fireEvent.click(screen.getByRole('button', { name: 'More' }));
  await screen.findByRole('dialog');
}
const none = () => waitFor(() => expect(document.querySelector('dialog[open]:not([data-closing])')).toBeNull());

it('opens a terminal in the folder on view, without a question, and goes to it', async () => {
  const { disk, link } = await open();
  await ofFolder();
  await press('Terminal here');
  expect(disk.of('term.new')).toEqual([{ ...SIZE, folder: '/home/mercy' }]);
  await waitFor(() => expect(currentPath()).toEqual(['mercy', 'terminal', 't12345678']));
  expect(link.ran.some(({ id }) => id === 'term.root.new')).toBe(false);
});

it.each([['photos', '/home/mercy/photos'], ['report.pdf', '/home/mercy']])('of %s in the list: in %s', async (name, folder) => {
  const { disk } = await open();
  await of(name);
  await press('Terminal here');
  expect(disk.of('term.new')).toEqual([{ ...SIZE, folder }]);
  await waitFor(() => expect(currentPath()).toEqual(['mercy', 'terminal', 't12345678']));
});

it('copies the whole path, of the folder on view and of a file', async () => {
  await open();
  await ofFolder();
  await press('Copy path');
  expect(written.mock.calls).toEqual([['/home/mercy']]);
  expect(await screen.findByText('Copied the path.')).toBeTruthy();
  await none();
  await of('report.pdf');
  await press('Copy path');
  expect(written.mock.calls.at(-1)).toEqual(['/home/mercy/report.pdf']);
});

it('is not there for several at once, which lie in no one place', async () => {
  await open();
  await of('photos', 'report.pdf');
  expect(sheet().getByRole('button', { name: 'Copy' })).toBeTruthy();
  for (const name of ['Terminal here', 'Copy path']) expect(sheet().queryByRole('button', { name })).toBeNull();
});

it('gives a name that is no text back as its bytes, and copies no path that leads nowhere', async () => {
  const { disk } = await open();
  await of('caf\ufffd');
  expect(sheet().queryByRole('button', { name: 'Copy path' })).toBeNull();
  await press('Terminal here');
  expect(disk.of('term.new')).toEqual([{ ...SIZE, folder_b: btoa('/home/mercy/caf\xe9').replace(/=+$/, '').replaceAll('+', '-').replaceAll('/', '_') }]);
});

it('as root it is one of root, asked for once; when he says no the sheet is still there', async () => {
  const { disk, link } = await open(['mercy', 'files', 'root', '/etc']);
  await of('hosts.conf');
  const here = sheet().getByRole('button', { name: 'Terminal here' });
  fireEvent.click(here);
  fireEvent.click(here);
  expect(await askedText()).toBe('Open a new root terminal on mercy? It can do anything there.');
  expect(screen.getAllByRole('button', { name: /^Hold to/ })).toHaveLength(1);
  await press('Cancel');
  await waitFor(() => expect(screen.queryByRole('button', { name: /^Hold to/ })).toBeNull());
  expect([disk.of('term.root.new'), currentPath()]).toEqual([[], ['mercy', 'files', 'root', '/etc']]);
  await press('Terminal here');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(currentPath()).toEqual(['mercy', 'terminal', 't87654321']));
  expect(link.ran.filter(({ id }) => id === 'term.root.new')).toMatchObject([{ signed: true, args: { ...SIZE, folder: '/etc' } }]);
  expect(disk.of('term.new')).toEqual([]);
});

it('says PowerShell on Windows', async () => {
  const { disk } = await open(['mercy', 'files', 'at', 'C:\\Users\\x'], { 'files.places': { rows: [{ id: 'home', name: 'Home', path: 'C:\\Users\\x' }] } }, { system: 'windows' });
  await ofFolder();
  expect(sheet().getByRole('button', { name: 'PowerShell here' })).toBeTruthy();
  expect(document.body.textContent).not.toMatch(/\broot\b|terminal/i);
  fireEvent.click(sheet().getByRole('button', { name: 'Close' }));
  await none();
  await of('report.pdf');
  await press('PowerShell here');
  expect(disk.of('term.new')).toEqual([{ ...SIZE, folder: 'C:\\Users\\x' }]);
});

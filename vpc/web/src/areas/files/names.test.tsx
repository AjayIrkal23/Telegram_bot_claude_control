import { act as settle, fireEvent, screen, within } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { startNav } from '../../core/state/nav.ts';
import { renderApp, renderArea, type RenderAreaOptions } from '../../core/testing.tsx';
import { fitPath } from './browse/PathTail.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { diskOf, entry, HOME } from './testing/disk.ts';
import { ItemLine } from './transfers/ItemLine.tsx';

/** What is read of a name, a path and a header: the whole name somewhere, its ending everywhere. */
let width = 390;
beforeAll(() => startNav([]));
beforeEach(() => { localStorage.clear(); forgetPlaces(); width = 390; vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width); });
afterEach(() => vi.restoreAllMocks());

const LONG = 'A report about the migration of the recording server to the new database with all attachments and every note of the meeting (final).pdf';
const FOLDERS = {
  '/home/mercy': [...HOME, entry(LONG), entry('camera-2025-12-23-00000.jpg'), entry('camera-2025-12-23-00001.jpg')],
  '/etc': [entry('hosts.conf', { owner: 'root' })],
  '/': () => { throw new VpcError('refused', 'No permission.', { reason: 'permission' }); },
};
const ROWS = [{ uri: 'trash:///1', name: 'notes.txt', path: '/home/mercy/notes.txt', type: 'file' as const, size: 88, deleted: '2025-10-01T08:00:00' }];

async function open(path: string[] = ['mercy', 'files'], options: RenderAreaOptions = {}) {
  const disk = diskOf(FOLDERS, { 'files.trash_list': { rows: ROWS } });
  const view = renderApp(path, { areas: [area], act: disk.answer, ...options });
  await settle(async () => {});
  return { ...view, disk };
}
const button = (name: string | RegExp) => screen.findByRole('button', { name }, { timeout: 5000 });
const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);

it('cuts a long name of a row in the middle, so its number and its ending stay', async () => {
  await open();
  await button('camera-2025-12-23-00000.jpg');
  expect(screen.getAllByText(/0000[01]\.jpg$/).map((one) => one.textContent)).toEqual(['2-23-00000.jpg', '2-23-00001.jpg']);
});

it('shows the whole name at the head of the sheet of a file', async () => {
  await open();
  fireEvent.click(await screen.findByRole('checkbox', { name: `Select ${LONG}` }, { timeout: 5000 }));
  await settle(async () => { fireEvent.click(await button('More')); });
  expect(sheet().getByRole('heading', { level: 2 }).textContent).toBe(LONG);
});

it('offers no folder above the disk itself', async () => {
  await open(['mercy', 'files', 'at', '/']);
  await screen.findByText('You may not look into this folder.', {}, { timeout: 5000 });
  expect(screen.queryByRole('button', { name: 'Open the folder above' })).toBeNull();
});

it('keeps the sign of the other PC at the top of his home, also when he came there over "Home"', async () => {
  await open(['mercy', 'files', 'at', '/home/mercy']);
  // The folder's own line; the style sheet hides the PC's line above it, which has such a sign too.
  const head = (await screen.findByRole('heading', { level: 1, name: 'Home' }, { timeout: 5000 })).closest('header')!;
  expect(within(head).getByRole('button', { name: 'Switch to girni' })).toBeTruthy();
});

it('says on a phone that this is the trash, and marks a row with its name as a key does', async () => {
  await open(['mercy', 'files', 'trash']);
  const row = await button(/^notes\.txt/);
  expect(screen.getByRole('heading', { level: 1, name: 'Trash' })).toBeTruthy();
  fireEvent.click(row);
  expect(await button('Restore 1')).toBeTruthy();
});

it('calls the trash of a Windows PC the Recycle Bin', async () => {
  await open(['mercy', 'files', 'trash'], { system: 'windows' });
  expect(await button('Empty the Recycle Bin')).toBeTruthy();
});

it('lets him take back the question to open as root', async () => {
  await open(['mercy', 'files']);
  await settle(async () => { fireEvent.click(await button('/ as root')); });
  await settle(async () => { fireEvent.click(sheet().getByRole('button', { name: 'Cancel' })); });
  expect(screen.queryByRole('button', { name: 'Hold to open as root on mercy' })).toBeNull();
});

it('names the PC on the red button of the selection', async () => {
  width = 800;
  await open(['mercy', 'files', 'root', '/etc']);
  fireEvent.click(await screen.findByRole('checkbox', { name: 'Select hosts.conf' }, { timeout: 5000 }));
  expect(within(screen.getByRole('toolbar', { name: 'Selected files' })).getByRole('button', { name: 'Delete on mercy' })).toBeTruthy();
});

it('leaves out whole folders at the left of a path that has not the room, and says so with "…/"', () => {
  const cut = (room: number, path: string) => {
    const box = { textContent: '' as string | null, clientWidth: room, get scrollWidth() { return this.textContent!.length; } };
    fitPath(box, box, path);
    return box.textContent;
  };
  expect(cut(99, '~/CODE_FILES/services/recording')).toBe('~/CODE_FILES/services/recording');
  expect(cut(20, '~/CODE_FILES/services/recording')).toBe('…/services/recording');
  expect(cut(5, '~/CODE_FILES/services/recording')).toBe('…/recording');
  expect(cut(9, 'C:\\Users\\x\\code')).toBe('…\\x\\code');
});

it('says in one sentence that a file lies on the PC under the name above it', async () => {
  await settle(async () => {
    renderArea(<ul><ItemLine item={{ id: 1, batch: 1, pc: 'mercy', root: false, file: new File(['x'], 'report.pdf'), size: 1, mtime: 0, dir: { path: '/home/mercy' }, name: 'report (2).pdf', was: 'report.pdf', replace: false, state: 'done', sent: 1, error: '' }} /></ul>);
  });
  expect(screen.getByText('Lies there under this name.')).toBeTruthy();
  expect(screen.queryByText(/here\./)).toBeNull();
});

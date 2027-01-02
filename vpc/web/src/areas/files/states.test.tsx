import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { runBack } from '../../core/telegram/buttons.ts';
import { startNav } from '../../core/state/nav.ts';
import { askedText, renderApp, sayYes, type RenderAreaOptions } from '../../core/testing.tsx';
import { bars } from '../overview/testing/late.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { diskOf, entry, HOME } from './testing/disk.ts';

beforeAll(() => startNav([]));
beforeEach(() => { localStorage.clear(); forgetPlaces(); });
afterEach(() => vi.restoreAllMocks());

const FOLDERS = { '/home/mercy': HOME, '/home/mercy/empty': [], '/etc': [entry('ssh')] };
const job = (id: string, more = {}) => ({ id, title: 'Search', kind: 'files.search', state: 'running', progress: null, line: '', started: 1, root: false, rows: [], ...more });
async function open(path: string[] = ['mercy', 'files'], disk = diskOf(FOLDERS), options: RenderAreaOptions = {}) {
  const view = renderApp(path, { areas: [area], act: disk.answer, ...options });
  if (options.unlocked === false) await screen.findByText('mercy is locked.', {}, { timeout: 5000 });
  else await screen.findByRole('button', { name: 'More about this folder' }, { timeout: 5000 });
  await settle(async () => {});
  return { ...view, disk };
}
const click = async (name: string | RegExp) => settle(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);
const folderSheet = async (name: string) => { await click('More about this folder'); await settle(async () => { fireEvent.click(sheet().getByRole('button', { name })); }); };

describe('a locked PC', () => {
  it('is said at once, with the way out, and not as a PC that does not answer', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const disk = diskOf(FOLDERS);
      await open(['mercy', 'files'], disk, { unlocked: false });
      expect(screen.getByText('mercy is locked.')).toBeTruthy();
      await settle(async () => { await vi.advanceTimersByTimeAsync(11_000); });
      expect(screen.queryByText('mercy has not answered.')).toBeNull();
      expect(disk.of('files.list')).toEqual([]);
    } finally { vi.useRealTimers(); }
  });

  it('says so in a folder, when the lock strikes there, and reads it again after the unlock', async () => {
    const { link } = await open();
    await screen.findByRole('button', { name: 'report.pdf' });
    await settle(async () => link.set({ unlocked: false }));
    expect(screen.getByText('mercy is locked.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'report.pdf' })).toBeNull();
    await settle(async () => link.set({ unlocked: true }));
    expect(await screen.findByRole('button', { name: 'report.pdf' })).toBeTruthy();
    expect(screen.queryByText('mercy is locked.')).toBeNull();
  });

  it('says so on the trash as well', async () => {
    const disk = diskOf(FOLDERS, { 'files.trash_list': { rows: [] } });
    const { link } = await open(['mercy', 'files'], disk);
    await click('Trash');
    await screen.findByText('The trash of mercy is empty.');
    await settle(async () => link.set({ unlocked: false }));
    expect(screen.getByText('mercy is locked.')).toBeTruthy();
    expect(screen.queryByText('The trash of mercy is empty.')).toBeNull();
  });
});

describe('a version that a save left beside a file', () => {
  const kept = entry('.notes.txt.1a2b3c4d.vpc-part', { type: 'file', kept: { of: 'notes.txt', title: 'Your text of 14:31' } });

  it('is shown by its title and its file, and asked about by the title', async () => {
    const disk = diskOf({ '/home/mercy': [kept, entry('notes.txt')] }, { 'files.read': { text: 'mine\n', size: 5, binary: false } });
    await open(['mercy', 'files'], disk);
    const row = await screen.findByRole('button', { name: 'Your text of 14:31, of notes.txt' });
    expect(row.textContent).toContain('Your text of 14:31notes.txt');
    await settle(async () => { fireEvent.click(row); });
    expect(sheet().getByRole('heading', { name: 'Your text of 14:31' })).toBeTruthy();
    expect(sheet().getByText(/^A version of notes\.txt that a save left beside it/)).toBeTruthy();
    await settle(async () => { fireEvent.click(sheet().getByRole('button', { name: 'Delete for good' })); });
    expect(sheet().getByRole('listitem').textContent).toBe('Your text of 14:31');
  });
});

describe('the order', () => {
  it('is turned round in words that say what comes first', async () => {
    const disk = diskOf(FOLDERS);
    await open(['mercy', 'files'], disk);
    await folderSheet('SortName');
    await settle(async () => { fireEvent.click(sheet().getByRole('tab', { name: 'Z to A' })); });
    await waitFor(() => expect(disk.of('files.list').at(-1)).toMatchObject({ sort: 'name', desc: true }));
    expect(sheet().queryByRole('tab', { name: 'Newest first' })).toBeNull();
  });
});

it('offers to add files to an empty folder, nothing to select, and says that hidden ones are not shown', async () => {
  await open(['mercy', 'files', 'at', '/home/mercy/empty']);
  expect(await screen.findByText('Hidden files are not shown.')).toBeTruthy();
  await click('More about this folder');
  expect(sheet().getByRole('button', { name: 'Folder sizes' })).toBeTruthy();
  expect(sheet().queryByRole('button', { name: 'Select everything' })).toBeNull();
  await settle(async () => { runBack(); });
  await click('Add files');
  expect(sheet().getByRole('button', { name: 'New folder' })).toBeTruthy();
});

it('looks again after something that was found has been thrown away', async () => {
  const disk = diskOf(FOLDERS, { 'files.search': { job: 's1' }, 'files.trash': { done: 1 } });
  const { link } = await open(['mercy', 'files'], disk);
  await click('Search here');
  fireEvent.change(await screen.findByRole('searchbox'), { target: { value: 'note' } });
  await click('Start the search');
  await settle(async () => link.tell('jobs', { rows: [job('s1', { state: 'done', rows: [{ path: '/home/mercy/notes.txt', type: 'file', size: 1, mtime: 1 }] })] }));
  await settle(async () => { fireEvent.click(screen.getByText('notes.txt')); });
  await settle(async () => { fireEvent.click(sheet().getByRole('button', { name: 'Trash' })); });
  await sayYes();
  await waitFor(() => expect(disk.of('files.search').length).toBe(2));
});

it('closes the search and the sizes with Back before it leaves the folder', async () => {
  await open(['mercy', 'files'], diskOf(FOLDERS, { 'files.du': { job: 'd1' } }));
  await click('Search here');
  expect(screen.getByRole('searchbox')).toBeTruthy();
  await settle(async () => { runBack(); });
  expect(screen.queryByRole('searchbox')).toBeNull();
  await folderSheet('Folder sizes');
  expect(screen.getByRole('heading', { name: 'Folder sizes' })).toBeTruthy();
  await settle(async () => { runBack(); });
  expect(screen.queryByRole('heading', { name: 'Folder sizes' })).toBeNull();
});

it('can end a long count, and says that it was ended', async () => {
  const disk = diskOf(FOLDERS, { 'files.du': { job: 'd1' } });
  const { link } = await open(['mercy', 'files'], disk);
  await folderSheet('Folder sizes');
  await settle(async () => link.tell('jobs', { rows: [job('d1', { kind: 'files.du', title: 'Sizes in mercy' })] }));
  await click('Stop counting');
  expect(await askedText()).toBe('Stop counting folder sizes on mercy?');
  await sayYes();
  await waitFor(() => expect(disk.of('job.cancel')).toEqual([{ id: 'd1' }]));
  await settle(async () => link.tell('jobs', { rows: [job('d1', { kind: 'files.du', state: 'cancelled' })] }));
  expect(screen.getByText('Stopped. Not every folder was counted.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Stop counting' })).toBeNull();
});

it('keeps what was seen when the PC stops answering, and offers nothing that needs it', async () => {
  const { link } = await open(['mercy', 'files'], diskOf(FOLDERS, { 'files.trash_list': { rows: [{ uri: 'trash:///a', name: 'old.log', path: '/home/mercy/old.log', deleted: '2025-10-01T08:00:00', type: 'file' }] } }));
  await screen.findByRole('button', { name: 'report.pdf' });
  await settle(async () => { fireEvent.click(screen.getByRole('checkbox', { name: 'Select report.pdf' })); });
  expect(screen.getByRole('toolbar', { name: 'Selected files' })).toBeTruthy();
  await settle(async () => link.set({ state: 'offline' }));
  expect(screen.getByRole('button', { name: 'report.pdf' })).toBeTruthy();
  expect(screen.getByText('mercy does not answer. This is what was seen before.')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Try now' })).toBeTruthy();
  expect(screen.queryByRole('toolbar', { name: 'Selected files' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Add files or a folder' })).toBeNull();
  await settle(async () => link.set({ state: 'ready' }));
  await click('Select nothing');                             // the bar of the selection is back, and it has a Trash of its own
  await click('Trash');
  await screen.findByRole('button', { name: 'Restore old.log' });
  await settle(async () => link.set({ state: 'offline' }));
  expect(screen.getByText('mercy does not answer. This is what was seen before.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Restore old.log' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Empty the trash' })).toBeNull();
});

it('waits for no folder of a PC that does not answer', async () => {
  const never = new Promise(() => {});
  const { link } = renderApp(['mercy', 'files', 'at', '/home/mercy'], { areas: [area], act: () => never });
  await screen.findByRole('status', { name: /^Loading/ }, { timeout: 5000 });
  await settle(async () => link.set({ state: 'offline' }));
  expect(screen.getByText('mercy does not answer.')).toBeTruthy();
  expect(await bars()).toEqual([]);
});

it('calls his home folder Home where something is moved to, not after the user', async () => {
  await open();
  await click('report.pdf');
  await settle(async () => { fireEvent.click(sheet().getByRole('button', { name: 'Move' })); });
  expect(await screen.findByRole('button', { name: 'Move to Home' })).toBeTruthy();
});

/** Every element whose size the page watches, with what the page does when that changes. */
function watching(): Map<Element, () => void> {
  const watched = new Map<Element, () => void>();
  vi.stubGlobal('ResizeObserver', class {
    look: () => void;
    constructor(look: () => void) { this.look = look; }
    observe(el: Element) { watched.set(el, this.look); }
    unobserve() {}
    disconnect() {}
  });
  return watched;
}

it('leaves as much room at the end of the list as the bar of the selection takes, whose buttons need more lines in a narrow one', async () => {
  const watched = watching();
  try {
    await open();
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select report.pdf' }));
    const bar = screen.getByRole('toolbar', { name: 'Selected files' });
    Object.defineProperty(bar, 'offsetHeight', { value: 164, configurable: true });
    watched.get(bar)!();
    expect(getComputedStyle(screen.getByRole('list', { name: 'Files in Home' })).getPropertyValue('--bar')).toBe('164px');
  } finally { vi.unstubAllGlobals(); }
});

it('leaves out whole folders at the left of a long way, also when it gets its room late, and "…" goes to the last of them', async () => {
  const watched = watching();
  try {
    await open(['mercy', 'files', 'at', '/home/mercy/CODE_FILES/face_detect'], diskOf({ ...FOLDERS, '/home/mercy/CODE_FILES': [], '/home/mercy/CODE_FILES/face_detect': [] }));
    await click('More about this folder');
    const way = sheet().getByRole('navigation', { name: 'Folder' });
    const shown = () => [...way.children].filter((one) => !(one as HTMLElement).hidden).map((one) => one.textContent);
    expect(shown()).toEqual(['~', '/CODE_FILES', '/face_detect']);
    // Room for two keys: every one counts as 100.
    Object.defineProperty(way, 'clientWidth', { value: 200, configurable: true });
    Object.defineProperty(way, 'scrollWidth', { get: () => 100 * shown().length, configurable: true });
    watched.get(way)?.();
    expect(shown()).toEqual(['', '/face_detect']);
    await settle(async () => { fireEvent.click(sheet().getByRole('button', { name: 'Folder further up' })); });
    expect(await screen.findByRole('heading', { name: 'CODE_FILES' })).toBeTruthy();
  } finally { vi.unstubAllGlobals(); }
});

it('says whose rights those of several are, and which rights close a folder', async () => {
  await open();
  for (const name of ['photos', 'report.pdf']) fireEvent.click(await screen.findByRole('checkbox', { name: `Select ${name}` }));
  await click('More');
  await settle(async () => { fireEvent.click(sheet().getByRole('button', { name: 'Permissions' })); });
  expect(await sheet().findByText('These are the rights of photos. Change sets them for all 2.')).toBeTruthy();
  expect(sheet().queryByText(/does not open/)).toBeNull();
  await settle(async () => { fireEvent.click(sheet().getByRole('switch', { name: 'Owner: Run' })); });
  expect(sheet().getByText('Without Read and Run for its owner a folder does not open.')).toBeTruthy();
});

it('says why everything could not be marked', async () => {
  const many = Array.from({ length: 300 }, (_, i) => entry(`file-${String(i).padStart(3, '0')}.log`));
  let broken = false;
  const disk = diskOf({ '/home/mercy': () => { if (broken) throw new VpcError('failed', 'The disk answers with an error.'); return many; } });
  await open(['mercy', 'files'], disk);
  await screen.findByRole('button', { name: 'file-000.log' });
  broken = true;
  await folderSheet('Select everything');
  expect(await screen.findByText('The disk answers with an error.')).toBeTruthy();
});

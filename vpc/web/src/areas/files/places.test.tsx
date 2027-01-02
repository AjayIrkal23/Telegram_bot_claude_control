import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { currentPath } from '../../core/state/nav.ts';
import { askedText, holdToConfirm, renderApp, sayYes, type RenderAreaOptions } from '../../core/testing.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { diskOf, entry, HOME } from './testing/disk.ts';

beforeEach(() => { localStorage.clear(); forgetPlaces(); });
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const FOLDERS = { '/home/mercy': HOME, '/media/mercy/STICK': [entry('photo.jpg')], '/etc': [entry('ssh')], '/home/mercy/CODE_FILES/face_detect': [entry('guard.py')] };
const job = (id: string, more = {}) => ({ id, title: 'Search', kind: 'files.search', state: 'running', progress: null, line: '', started: 1, root: false, rows: [], ...more });
async function open(path: string[], more: Record<string, unknown> = {}, options: RenderAreaOptions = {}) {
  const disk = diskOf(FOLDERS, more);
  const view = renderApp(path, { areas: [area], act: disk.answer, ...options });
  await screen.findByRole(path[2] === 'root' ? 'heading' : 'navigation', { name: path[2] === 'root' ? 'etc' : 'Places' }, { timeout: 5000 });
  await settle(async () => {});
  return { ...view, disk };
}
const click = async (name: string | RegExp) => settle(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);

describe('the search', () => {
  const find = async (text: string) => {
    fireEvent.change(await screen.findByRole('searchbox'), { target: { value: text } });
    await click('Start the search');
  };
  it('draws the rows of the job that the answer named, while it works, and opens what was found', async () => {
    const { disk, link } = await open(['mercy', 'files'], { 'files.search': { job: 'j7' } });
    await click('Search here');
    await find('guard');
    expect(disk.of('files.search')).toEqual([{ root: '/home/mercy', q: 'guard', content: false }]);
    const row = (path: string, type = 'file') => ({ path, type, size: 100, mtime: 1_766_000_000 });
    await settle(async () => link.tell('jobs', { rows: [job('j6', { rows: [row('/elsewhere/guard.old')] }), job('j7', { rows: [row('/home/mercy/CODE_FILES/face_detect/guard.py')] })] }));
    expect(await screen.findByText('guard.py')).toBeTruthy();
    expect(screen.queryByText('guard.old')).toBeNull();
    expect(screen.getByText('1 so far')).toBeTruthy();
    await settle(async () => link.tell('jobs', { rows: [job('j7', { state: 'done', rows: [row('/home/mercy/CODE_FILES/face_detect/guard.py'), row('/home/mercy/CODE_FILES/face_detect', 'dir')] })] }));
    expect(screen.getByText('2 found')).toBeTruthy();
    await settle(async () => { fireEvent.click(screen.getByText('face_detect')); });
    expect(currentPath()).toEqual(['mercy', 'files', 'at', '/home/mercy/CODE_FILES/face_detect']);
  });

  it('looks into the files too, as root through rfiles, and can be stopped', async () => {
    const { disk, link } = await open(['mercy', 'files', 'root', '/etc'], { 'rfiles.search': ({ content }: any) => ({ job: content ? 'r1' : 'r0' }) });
    await click('Search here');
    await find('PermitRoot');
    fireEvent.click(screen.getByRole('tab', { name: 'Content' }));
    await waitFor(() => expect(disk.of('rfiles.search')).toEqual([{ root: '/etc', q: 'PermitRoot', content: false }, { root: '/etc', q: 'PermitRoot', content: true }]));
    await settle(async () => link.tell('jobs', { rows: [job('r1', { root: true, rows: [{ path: '/etc/ssh/sshd_config', type: 'file', size: 1, mtime: 1, line: 33, text: 'PermitRootLogin no' }] })] }));
    expect(screen.getByTitle('/etc/ssh/sshd_config').textContent).toBe('sshd_config ssh');       // the name first: at the end of a long way it would be cut off
    expect(screen.getByText('PermitRootLogin no').parentElement?.textContent).toBe('33 PermitRootLogin no');
    await click('Stop');
    await sayYes();
    await waitFor(() => expect(disk.of('job.cancel_root')).toEqual([{ id: 'r0' }, { id: 'r1' }]));       // the one by names ended when he asked for the other
  });

  it('says that nothing was found, or why it did not work', async () => {
    const { link } = await open(['mercy', 'files'], { 'files.search': { job: 'j7' } });
    await click('Search here');
    await find('x');
    await settle(async () => link.tell('jobs', { rows: [job('j7', { state: 'done' })] }));
    expect(screen.getByText('Nothing found.')).toBeTruthy();
    await settle(async () => link.tell('jobs', { rows: [job('j7', { state: 'failed', line: 'rg is broken' })] }));
    expect(screen.getByText('rg is broken')).toBeTruthy();
  });
});

it('counts the folders, the largest first, and goes into one', async () => {
  const { disk, link } = await open(['mercy', 'files'], { 'files.du': { job: 'd1' } });
  await click('More about this folder');
  await settle(async () => { fireEvent.click(sheet().getByRole('button', { name: 'Folder sizes' })); });
  expect(disk.of('files.du')).toEqual([{ path: '/home/mercy' }]);
  await settle(async () => link.tell('jobs', { rows: [job('d1', { kind: 'files.du', state: 'done', rows: [{ path: '/home/mercy/photos', bytes: 1048576 }, { path: '/home/mercy/CODE_FILES', bytes: 3145728 }, { path: '/home/mercy', bytes: 5242880 }] })] }));
  expect(screen.getByRole('heading', { name: '5.0 MB in Home' })).toBeTruthy();
  const rows = () => screen.getAllByRole('button').map((one) => one.textContent ?? '').filter((text) => /\d MB$/.test(text));
  expect(rows()).toEqual(['CODE_FILES3.0 MB', 'photos1.0 MB']);
});

describe('the trash', () => {
  const ROWS = [{ uri: 'trash:///a.txt', name: 'a.txt', path: '/home/mercy/Downloads/a.txt', type: 'file', size: 1, deleted: '2025-12-23T09:00:00' }, { uri: 'trash:///b', name: 'b', path: '/home/mercy/b', type: 'dir', size: 0, deleted: '2025-12-22T09:00:00' }];
  it('gives one back, or those that he marks, and is read again', async () => {
    let rows = ROWS;
    const { disk } = await open(['mercy', 'files', 'trash'], { 'files.trash_list': () => ({ rows }), 'files.restore': ({ uris }: any) => { rows = rows.filter(({ uri }) => !uris.includes(uri)); return { done: 1 }; } });
    // Where it came from gives way; when it was thrown away stands by itself and stays.
    const line = (await screen.findByText('~/Downloads')).parentElement!;
    expect(line.textContent).toMatch(/^~\/Downloads· \S/);
    await click('Restore a.txt');
    await waitFor(() => expect(screen.queryByText('a.txt')).toBeNull());
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select b' }));
    fireEvent.click(screen.getByText('b'));                                                       // a tap on the name does the same as one on the box
    expect(screen.queryByRole('button', { name: 'Restore 1' })).toBeNull();
    fireEvent.click(screen.getByText('b'));
    await click('Restore 1');
    expect(disk.of('files.restore')).toEqual([{ uris: ['trash:///a.txt'] }, { uris: ['trash:///b'] }]);
    expect(await screen.findByText('The trash of mercy is empty.')).toBeTruthy();
  });

  it('is emptied with a held button', async () => {
    let rows = ROWS;
    const { disk } = await open(['mercy', 'files', 'trash'], { 'files.trash_list': () => ({ rows }), 'files.trash_empty': () => { rows = []; } });
    // A short message stands above this bar (core/shell/Overlays.tsx).
    expect((await screen.findByRole('button', { name: 'Empty the trash' })).closest('[data-foot]')).not.toBeNull();
    await click('Empty the trash');
    expect(disk.of('files.trash_empty')).toEqual([]);
    await holdToConfirm();
    await waitFor(() => expect(disk.of('files.trash_empty')).toEqual([{}]));
    expect(await screen.findByText('The trash of mercy is empty.')).toBeTruthy();
  });

  it('is read again when not everything could be deleted', async () => {
    let rows = ROWS;
    const { disk } = await open(['mercy', 'files', 'trash'], { 'files.trash_list': () => ({ rows }), 'files.trash_empty': () => { rows = rows.slice(1); throw new VpcError('failed', 'b could not be deleted.'); } });
    await click('Empty the trash');
    await holdToConfirm();
    await waitFor(() => expect(screen.queryByText('a.txt')).toBeNull());
    expect(screen.getByRole('checkbox', { name: 'Select b' })).toBeTruthy();
    expect(disk.of('files.trash_list')).toHaveLength(2);
  });

  it('says of girni that its trash does not last', async () => {
    const disk = diskOf(FOLDERS);
    renderApp(['girni', 'files'], { pc: 'girni', page: 'mercy', areas: [area], act: disk.answer });
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select report.pdf' }, { timeout: 5000 }));
    await settle(async () => { fireEvent.click(within(screen.getByRole('toolbar')).getByRole('button', { name: 'Trash' })); });
    expect(await askedText()).toBe('Move report.pdf to the trash of girni? Colleagues work on girni. It may be emptied there without notice.');
  });
});

it('takes him to where a locked drive gets its password, and says so where the PC cannot take one', async () => {
  const safe = { id: 'x', name: 'Safe', size: 64e9, mounted_at: null, removable: true, locked: true };
  const { disk, link } = await open(['mercy', 'files', 'drives'], {}, { topics: { drives: { rows: [safe] } } });
  const all = link.get().actions;
  await settle(async () => link.set({ actions: new Map([...all].filter(([id]) => id !== 'drive.unlock')) }));
  expect(screen.getByText('It has a password. Open it at the PC.')).toBeTruthy();
  await settle(async () => link.set({ actions: all }));
  await click(/^Safe/);
  expect(currentPath()).toEqual(['mercy', 'settings', 'drives']);
  expect(disk.of('drive.mount')).toEqual([]);
});

it('opens a stick, and goes in when the PC says where it is', async () => {
  const stick = { id: 'usb1', name: 'STICK', size: 32e9, mounted_at: null as string | null, removable: true, locked: false };
  const { disk, link } = await open(['mercy', 'files', 'drives'], {}, { topics: { drives: { rows: [stick, { ...stick, id: 'x', name: 'Safe', locked: true }] } } });
  expect(screen.getByText('Locked. Tap to unlock it.')).toBeTruthy();
  await click(/^STICK/);
  expect(disk.of('drive.mount')).toEqual([{ id: 'usb1' }]);
  expect(currentPath()).toEqual(['mercy', 'files', 'drives']);
  await settle(async () => link.tell('drives', { rows: [{ ...stick, mounted_at: '/media/mercy/STICK' }] }));
  expect(await screen.findByRole('button', { name: 'photo.jpg' })).toBeTruthy();
});

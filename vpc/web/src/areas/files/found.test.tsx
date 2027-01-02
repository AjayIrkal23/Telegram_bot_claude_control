import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { back, startNav } from '../../core/state/nav.ts';
import { askedText, renderApp, type RenderAreaOptions } from '../../core/testing.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { diskOf, entry, HOME } from './testing/disk.ts';

/** The search, the sizes, the drives and the trash while the PC forgets, fails, is locked or does not answer. */
beforeAll(() => startNav([]));
beforeEach(() => { localStorage.clear(); forgetPlaces(); });
afterEach(() => vi.restoreAllMocks());

const FOLDERS = { '/home/mercy': HOME, '/etc': [entry('ssh')] };
const job = (id: string, more = {}) => ({ id, title: 'Search', kind: 'files.search', state: 'running', progress: null, line: '', started: 1, root: false, rows: [], ...more });
const row = (path: string) => ({ path, type: 'file', size: 1, mtime: 1 });
async function open(path: string[] = ['mercy', 'files'], more: Record<string, unknown> = {}, options: RenderAreaOptions = {}) {
  const disk = diskOf(FOLDERS, more);
  const view = renderApp(path, { areas: [area], act: disk.answer, ...options });
  if (path.length < 4 && path[2]) await screen.findByRole('navigation', { name: 'Places' }, { timeout: 5000 });
  else await screen.findByRole('button', { name: 'More about this folder' }, { timeout: 5000 });
  await settle(async () => {});
  return { ...view, disk };
}
const click = async (name: string | RegExp) => settle(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);
const press = async (name: string | RegExp) => settle(async () => { fireEvent.click(sheet().getByRole('button', { name })); });
const find = async (text: string) => { await click('Search here'); fireEvent.change(await screen.findByRole('searchbox'), { target: { value: text } }); };
const submit = async () => settle(async () => { fireEvent.submit(screen.getByRole('searchbox').closest('form')!); });

describe('a search', () => {
  it('keeps what it found when the PC forgets the rows of older jobs, and then the job', async () => {
    const { link } = await open(undefined, { 'files.search': { job: 's1' } });
    await find('note');
    await click('Start the search');
    const done = job('s1', { state: 'done', rows: [row('/home/mercy/notes.txt')] });
    await settle(async () => link.tell('jobs', { rows: [done] }));
    expect(screen.getByText('notes.txt')).toBeTruthy();
    await settle(async () => link.tell('jobs', { rows: [{ ...done, rows: [] }] }));
    expect(screen.getByText('notes.txt')).toBeTruthy();
    await settle(async () => link.tell('jobs', { rows: [] }));
    expect(screen.getByText('notes.txt')).toBeTruthy();
    expect(screen.getByText('1 found')).toBeTruthy();
  });

  it('that is gone in the middle, because the service of the PC began anew, does not go on for ever', async () => {
    const { link } = await open(undefined, { 'files.search': { job: 's1' } });
    await find('note');
    await click('Start the search');
    await settle(async () => link.tell('jobs', { rows: [job('s1', { rows: [row('/home/mercy/notes.txt')] })] }));
    await settle(async () => link.tell('jobs', { rows: [] }));
    expect(screen.queryByRole('button', { name: 'Stop' })).toBeNull();
    expect(screen.getByText('mercy ended it before it was through.')).toBeTruthy();
    expect(screen.getByText('notes.txt')).toBeTruthy();
  });

  it('is one at a time: a new one, and leaving it, end the one that runs, without a question', async () => {
    let count = 0;
    const { disk, link } = await open(undefined, { 'files.search': () => ({ job: `s${count += 1}` }) });
    await find('a');
    await submit();
    await settle(async () => link.tell('jobs', { rows: [job('s1')] }));
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'ab' } });
    await submit();
    expect(disk.of('job.cancel')).toEqual([{ id: 's1' }]);
    await settle(async () => link.tell('jobs', { rows: [job('s1', { state: 'cancelled' }), job('s2')] }));
    await click('Back to the folder');
    await waitFor(() => expect(disk.of('job.cancel')).toEqual([{ id: 's1' }, { id: 's2' }]));
    expect(document.querySelector('dialog[open]')).toBeNull();
  });

  it('shows the last of two that were begun at once, also when the first one answers later', async () => {
    const waits: ((made: { job: string }) => void)[] = [];
    const { disk, link } = await open(undefined, { 'files.search': () => new Promise((done) => { waits.push(done); }) });
    await find('a');
    await submit();
    expect(screen.getByRole('button', { name: 'Stop' })).toBeTruthy();                     // it says at once that it looks
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'ab' } });
    await submit();
    await settle(async () => { waits[1]({ job: 'new' }); });
    await settle(async () => { waits[0]({ job: 'old' }); });
    await settle(async () => link.tell('jobs', { rows: [job('old', { rows: [row('/x/wrong')] }), job('new', { rows: [row('/x/right')] })] }));
    expect(screen.getByText('right')).toBeTruthy();
    expect(screen.queryByText('wrong')).toBeNull();
    expect(disk.of('job.cancel')).toEqual([{ id: 'old' }]);
  });

  it('can be stopped before the PC has begun, and says of one that was stopped that it is not all', async () => {
    let made = (_: { job: string }) => {};
    const { disk, link } = await open(undefined, { 'files.search': () => new Promise((done) => { made = done; }) });
    await find('a');
    await submit();
    await click('Stop');
    expect(screen.getByRole('button', { name: 'Start the search' })).toBeTruthy();
    await settle(async () => { made({ job: 'x1' }); });
    expect(disk.of('job.cancel')).toEqual([{ id: 'x1' }]);
    await submit();
    await settle(async () => { made({ job: 'x2' }); });
    await settle(async () => link.tell('jobs', { rows: [job('x2', { state: 'cancelled', rows: [row('/home/mercy/a.txt')] })] }));
    expect(screen.getByText('1 found before it was stopped')).toBeTruthy();
  });

  it('for more text than the PC takes is refused in words, not in those of the registry', async () => {
    const { disk } = await open();
    await find('x'.repeat(201));
    await submit();
    expect(screen.getByText('A search has at most 200 characters.')).toBeTruthy();
    expect(disk.of('files.search')).toEqual([]);
  });

  it('ends one of root as root', async () => {
    const { disk, link } = await open(['mercy', 'files', 'root', '/etc'], { 'rfiles.search': { job: 'r1' } });
    await find('a');
    await submit();
    await settle(async () => link.tell('jobs', { rows: [job('r1', { root: true })] }));
    await click('Back to the folder');
    await waitFor(() => expect(disk.of('job.cancel_root')).toEqual([{ id: 'r1' }]));
    expect(disk.of('job.cancel')).toEqual([]);
  });
});

it('calls his home folder Home wherever it is named, not after the user, whose name is that of the PC', async () => {
  const chat = { rows: [{ id: 'home', name: 'Home', path: '/home/mercy' }], chat: [] };
  const { link } = await open(undefined, { 'files.du': { job: 'd1' }, 'files.places': chat }, { caps: { chat: true } });
  expect(screen.getByRole('list', { name: 'Files in Home' })).toBeTruthy();
  await find('x');
  expect(screen.getByPlaceholderText('Search in Home')).toBeTruthy();
  await click('Back to the folder');
  await click('More about this folder');
  await settle(async () => { fireEvent.click(sheet().getByRole('switch', { name: 'Allow the chat to save here' })); });
  expect(await askedText()).toBe('Let files from the chat be saved in Home on mercy? A file that arrives there can be one that programs read on their own, such as CLAUDE.md or conftest.py.');
  await press('Cancel');
  await waitFor(() => expect(sheet().getByRole('button', { name: 'Folder sizes' })).toBeTruthy());
  await press('Folder sizes');
  await settle(async () => link.tell('jobs', { rows: [job('d1', { kind: 'files.du', state: 'done', rows: [{ path: '/home/mercy', bytes: 5242880 }] })] }));
  expect(screen.getByRole('heading', { name: '5.0 MB in Home' })).toBeTruthy();
});

describe('the sizes', () => {
  const count = async () => { await click('More about this folder'); await press('Folder sizes'); };
  it('are not counted on when he leaves, because nothing else in the app shows that and could end it', async () => {
    const { disk, link } = await open(undefined, { 'files.du': { job: 'd1' } });
    await count();
    await settle(async () => link.tell('jobs', { rows: [job('d1', { kind: 'files.du' })] }));
    await click('Back to the folder');
    expect(disk.of('job.cancel')).toEqual([{ id: 'd1' }]);
  });

  it('say why there are none, not that there is no folder, and are counted again where he is', async () => {
    let busy = true;
    const { disk, link } = await open(undefined, { 'files.du': () => { if (busy) throw new VpcError('busy', 'Too many jobs run already.'); return { job: 'd2' }; } });
    await count();
    expect(await screen.findByText('Too many jobs run already.')).toBeTruthy();
    expect(screen.queryByText('No folder in here.')).toBeNull();
    busy = false;
    await click('Try again');
    expect(disk.of('files.du')).toHaveLength(2);
    await settle(async () => link.tell('jobs', { rows: [job('d2', { kind: 'files.du', rows: [{ path: '/home/mercy/photos', bytes: 1048576 }] })] }));
    expect(screen.getByText('photos')).toBeTruthy();
  });
});

describe('the drives', () => {
  const rows = [{ id: 'sda1', name: 'Recordings', size: 8e12, mounted_at: '/media/mercy/Recordings', removable: false, locked: false }];
  it('stay when the PC does not answer, or cannot read them, and say so; behind the lock there are none', async () => {
    const { link } = await open(['mercy', 'files', 'drives'], {}, { topics: { drives: { rows } } });
    expect(screen.getByText('Recordings')).toBeTruthy();
    await settle(async () => link.set({ state: 'offline' }));
    expect(screen.getByText('mercy does not answer. This is what was seen before.')).toBeTruthy();
    await settle(async () => link.set({ state: 'ready' }));
    expect(screen.queryByText(/^mercy does not answer/)).toBeNull();
    await settle(async () => link.tell('drives', new VpcError('failed', 'udisks does not answer.')));
    expect(screen.getByText('udisks does not answer.')).toBeTruthy();
    expect(screen.getByText('Recordings')).toBeTruthy();
    await settle(async () => link.tell('drives', new VpcError('locked', 'mercy is locked.')));
    expect(screen.getByText('mercy is locked.')).toBeTruthy();
    expect(screen.queryByText('Recordings')).toBeNull();
  });
});

it('finds a list where he left it when he comes back to its folder or from the search, and at its top when it is sorted anew', async () => {
  const many = Array.from({ length: 60 }, (_, i) => entry(`f${i + 10}.txt`));
  const disk = diskOf({ '/home/mercy': [entry('photos'), ...many], '/home/mercy/photos': [entry('a.jpg')] });
  renderApp(['mercy', 'files', 'at', '/home/mercy'], { areas: [area], act: disk.answer });
  const list = () => screen.findByRole('list', { name: 'Files in Home' }, { timeout: 5000 });
  const first = await list();
  first.scrollTop = 220;
  fireEvent.scroll(first);
  await click('photos, folder');
  expect((await screen.findByRole('list', { name: 'Files in photos' })).scrollTop).toBe(0);
  await settle(async () => { back(); });
  expect((await list()).scrollTop).toBe(220);
  await click('Search here');
  await click('Back to the folder');
  expect((await list()).scrollTop).toBe(220);
  await click('More about this folder');
  await press(/^Sort/);
  await press('Size');
  await waitFor(() => expect(disk.of('files.list').at(-1)).toMatchObject({ sort: 'size' }));
  expect((await list()).scrollTop).toBe(0);
});

it('has the line at its top on a computer beside the trash and the drives too, so that the places below it stay where they are', async () => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 1440);
  for (const [what, name] of [['trash', 'Trash'], ['drives', 'Drives']]) {
    const view = await open(['mercy', 'files', what], { 'files.trash_list': { rows: [] } }, { topics: { drives: { rows: [] } } });
    expect(screen.getByRole('heading', { level: 1, name }).closest('header')?.textContent).toBe(`M${name}mercy`);
    view.unmount();
  }
});

it('says of a trash with more than one answer can hold that there is more', async () => {
  const kept = { uri: 'trash:///a', name: 'a.txt', path: '/home/mercy/a.txt', type: 'file', size: 1, deleted: '2025-12-23T09:00:00' };
  await open(['mercy', 'files', 'trash'], { 'files.trash_list': { rows: [kept], total: 21_000 } });
  expect(await screen.findByText('The last 1 of 21,000. The others are listed at the PC.')).toBeTruthy();
});

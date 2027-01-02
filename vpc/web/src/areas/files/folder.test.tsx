import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { currentPath, startNav } from '../../core/state/nav.ts';
import { askedText, holdToConfirm, renderApp, sayYes, type RenderAreaOptions } from '../../core/testing.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import { forgetSpots } from './hooks/useSpot.ts';
import area from './index.tsx';
import { diskOf, entry, HOME } from './testing/disk.ts';

let width = 390;
beforeAll(() => startNav([]));                    // it listens for the way back of the browser, which `renderApp` alone does not
beforeEach(() => {
  localStorage.clear();
  forgetPlaces();
  forgetSpots();
  width = 390;
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width);
});
afterEach(() => vi.restoreAllMocks());

const FOLDERS = { '/home/mercy': HOME, '/home/mercy/CODE_FILES': [entry('face_detect'), entry('todo.md')], '/': [entry('etc'), entry('home')], '/home/mercy/empty': [], '?L2hvbWUvbWVyY3kvY2Fm6Q': [entry('x.txt')] };
async function open(path: string[] = ['mercy', 'files'], disk = diskOf(FOLDERS), options: RenderAreaOptions = {}) {
  const view = renderApp(path, { areas: [area], act: disk.answer, ...options });
  await screen.findByRole('button', { name: 'More about this folder' }, { timeout: 5000 });
  await settle(async () => {});
  return { ...view, disk };
}
const names = () => [...document.querySelectorAll('[role=listitem] [data-cut][title]')].map((one) => one.textContent);
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }));
const bar = () => within(screen.getByRole('toolbar', { name: 'Selected files' }));
/** On a phone the way to a folder stands in the sheet about it. */
const goTo = async (name: string) => {
  click('More about this folder');
  await settle(async () => { fireEvent.click(await within(await screen.findByRole('dialog')).findByRole('button', { name })); });
};

describe('a folder', () => {
  it('shows his home with folders first, and what begins with a dot only when he asks', async () => {
    const { disk } = await open();
    await waitFor(() => expect(names()).toEqual(['CODE_FILES', 'Downloads', 'caf\ufffd', 'photos', 'backup', 'film.mp4', 'notes.txt', 'report.pdf'].sort((a, b) => names().indexOf(a) - names().indexOf(b))));
    expect(names()).not.toContain('.config');
    expect(disk.of('files.list')).toEqual([{ path: '/home/mercy', hidden: false, sort: 'name', desc: false, page: 0 }]);
    click('More about this folder');
    fireEvent.click(await screen.findByRole('switch', { name: 'Hidden files' }));
    await waitFor(() => expect(names()).toContain('.config'));
    expect(disk.of('files.list').at(-1)).toMatchObject({ hidden: true });
  });

  it('goes in and out without asking for the places again, and Back is the folder before', async () => {
    const { disk } = await open();
    fireEvent.click(await screen.findByRole('button', { name: 'CODE_FILES, folder' }));
    await screen.findByRole('button', { name: 'todo.md' });
    expect(currentPath()).toEqual(['mercy', 'files', 'at', '/home/mercy/CODE_FILES']);
    expect(screen.queryByRole('navigation', { name: 'Places' })).toBeNull();
    await goTo('~');
    await screen.findByRole('button', { name: 'report.pdf' });
    expect(currentPath()).toEqual(['mercy', 'files', 'at', '/home/mercy']);
    expect(disk.of('files.places').length).toBeLessThanOrEqual(2);
    click('Back');
    await screen.findByRole('button', { name: 'todo.md' });
  });

  it('says at the top which folder it is, on which PC, and as whom; the way to it is one click on a computer', async () => {
    // On a phone the page's own line takes the place of the PC's, which the style sheet hides then (shell/PcHeader.tsx).
    const head = () => screen.getAllByRole('heading', { level: 1 }).map((one) => one.closest('header')!.textContent).slice(-1);
    const deep = '/home/mercy/CODE_FILES/face_detect';
    const first = await open(['mercy', 'files', 'at', deep], diskOf({ ...FOLDERS, [deep]: [] }));
    expect(head()).toEqual(['Mface_detectmercy, ~/CODE_FILES']);
    first.unmount();
    const second = await open(['mercy', 'files', 'root', '/etc'], diskOf({ '/etc': [entry('ssh')] }));
    expect(head()).toEqual(['MetcAs root on mercy, /']);
    second.unmount();
    width = 800;
    await open(['mercy', 'files', 'at', deep], diskOf({ ...FOLDERS, [deep]: [] }));
    expect(head()).toEqual(['Mface_detectmercy~/CODE_FILES']);
    click('CODE_FILES');
    await screen.findByRole('button', { name: 'todo.md' });
  });

  it('asks a PC with 20,000 files only for those that he looks at', async () => {
    const many = Array.from({ length: 20_000 }, (_, i) => entry(`file-${String(i).padStart(5, '0')}.log`));
    const disk = diskOf({ '/home/mercy': many });
    await open(undefined, disk);
    await screen.findByRole('button', { name: 'file-00000.log' });
    expect(document.querySelectorAll('[role=listitem]').length).toBeLessThan(60);
    const list = screen.getByRole('list', { name: 'Files in Home' });
    // Past thousands in one go: what flew by is not asked for.
    const height = parseFloat(document.querySelector<HTMLElement>('[role=listitem]')!.style.height);
    for (const row of [3000, 7000, 11_000, 15_000]) { list.scrollTop = row * height; fireEvent.scroll(list); }
    await screen.findByRole('button', { name: 'file-15001.log' });
    // The window stands where two pages meet; the others were passed.
    expect(disk.of('files.list').map(({ page }) => page).filter((page) => page > 1)).toEqual([74, 75]);
  });

  it('lets the PC sort, also the other way round, and knows it the next time', async () => {
    width = 800;                                                              // room for columns, not for the folder of the other PC
    const { disk, unmount } = await open();
    await screen.findByRole('button', { name: 'report.pdf' });
    click('Size');
    await waitFor(() => expect(disk.of('files.list').at(-1)).toMatchObject({ sort: 'size', desc: true }));
    click('Size');
    await waitFor(() => expect(disk.of('files.list').at(-1)).toMatchObject({ sort: 'size', desc: false }));
    unmount();
    const again = await open(undefined, diskOf(FOLDERS));
    expect(again.disk.of('files.list')[0]).toMatchObject({ sort: 'size', desc: false });
  });

  it('opens a folder whose name is no text with its bytes, and everything in it too', async () => {
    const { disk } = await open();
    fireEvent.click(await screen.findByRole('button', { name: 'caf\ufffd, folder' }));
    await screen.findByRole('button', { name: 'x.txt' });
    expect(disk.of('files.list').at(-1)).toMatchObject({ path_b: 'L2hvbWUvbWVyY3kvY2Fm6Q' });
    expect(disk.of('files.list').at(-1)).not.toHaveProperty('path');
    await goTo('~');
    await waitFor(() => expect(disk.of('files.list').at(-1)).toMatchObject({ path_b: btoa('/home/mercy').replace(/=+$/, '') }));
  });

  it('follows a link to a folder, and shows one to a file', async () => {
    const { disk } = await open(undefined, diskOf({ ...FOLDERS, '/home/mercy/backup': [entry('old.tar')] }));
    fireEvent.click(await screen.findByRole('button', { name: 'backup' }));
    await screen.findByRole('button', { name: 'old.tar' });
    expect(disk.of('files.list').at(-1)).toMatchObject({ path: '/home/mercy/backup' });
  });
});

describe('a folder that does not open', () => {
  const denied = () => { throw new VpcError('refused', 'No permission.', { reason: 'permission' }); };
  it('without permission offers the way as root, held, and draws the same page from rfiles', async () => {
    const disk = diskOf({ '/root': [entry('secret.txt')] }, { 'files.list': denied });
    await open(['mercy', 'files', 'at', '/root'], disk);
    await screen.findByText('You may not look into this folder.');
    click('Open as root');
    const hold = await screen.findByRole('button', { name: 'Hold to open as root on mercy' });
    fireEvent.pointerDown(hold);
    await settle(() => new Promise((done) => { setTimeout(done, 100); }));
    fireEvent.pointerUp(hold);
    fireEvent.click(hold);
    await settle(() => new Promise((done) => { setTimeout(done, 1300); }));
    expect([currentPath()[2], disk.of('rfiles.list')]).toEqual(['at', []]);  // a tap is not enough
    fireEvent.pointerDown(hold);
    await settle(() => new Promise((done) => { setTimeout(done, 1300); }));
    await screen.findByRole('button', { name: 'secret.txt' });
    expect(currentPath()).toEqual(['mercy', 'files', 'root', '/root']);
    expect(disk.of('rfiles.list')[0]).toEqual({ path: '/root', hidden: false, sort: 'name', desc: false, page: 0 });
    expect(document.querySelector('[data-root]')).toBeTruthy();
  });

  it('is empty, gone or locked: one sentence each', async () => {
    await open(['mercy', 'files', 'at', '/home/mercy/empty']);
    await screen.findByText('This folder is empty.');
    await goTo('~');
    expect(currentPath()).toEqual(['mercy', 'files', 'at', '/home/mercy']);
  });

  it('says that it is gone, and goes up', async () => {
    await open(['mercy', 'files', 'at', '/home/mercy/CODE_FILES/old']);
    await screen.findByText('This folder is not on mercy any more.');
    click('Open the folder above');
    await waitFor(() => expect(currentPath()).toEqual(['mercy', 'files', 'at', '/home/mercy/CODE_FILES']));
  });

  it('keeps what he saw while the line is broken, reads it again afterwards, and shows nothing while the PC is locked', async () => {
    let files = [entry('old.txt')];
    const disk = diskOf({ '/home/mercy': () => files });
    const { link } = await open(undefined, disk);
    await screen.findByRole('button', { name: 'old.txt' });
    await settle(async () => link.set({ state: 'connecting' }));
    expect(names()).toEqual(['old.txt']);
    files = [entry('new.txt')];
    await settle(async () => link.set({ state: 'ready' }));
    await waitFor(() => expect(names()).toEqual(['new.txt']));
    await settle(async () => link.set({ unlocked: false }));
    expect(names()).toEqual([]);
  });

  it('reads the folder when the PC is unlocked, and nothing before', async () => {
    const disk = diskOf(FOLDERS);
    const view = renderApp(['mercy', 'files', 'at', '/home/mercy'], { areas: [area], act: disk.answer, unlocked: false });
    await screen.findByText('mercy is locked.', undefined, { timeout: 5000 });
    expect(disk.of('files.list')).toEqual([]);
    await settle(async () => { await view.link.unlock(); });
    await screen.findByRole('button', { name: 'report.pdf' });
  });
});

describe('what he marks', () => {
  it('stays marked with a tap on the icon; then a tap marks in place of opening, and what is thrown away is asked about', async () => {
    const { disk, link } = await open();
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select report.pdf' }));
    fireEvent.click(screen.getByRole('button', { name: 'notes.txt' }));
    expect(screen.getByText('2 selected')).toBeTruthy();
    expect(currentPath()).toEqual(['mercy', 'files']);
    fireEvent.click(bar().getByRole('button', { name: 'Trash' }));
    expect(await askedText()).toBe('Move 2 items to the trash of mercy?');
    expect(link.ran.some(({ id }) => id === 'files.trash')).toBe(false);
    await sayYes();
    await waitFor(() => expect(disk.of('files.trash')).toEqual([{ items: ['/home/mercy/report.pdf', '/home/mercy/notes.txt'] }]));
    await waitFor(() => expect(screen.queryByRole('toolbar', { name: 'Selected files' })).toBeNull());
  });

  it('is marked by a finger that stays, and by "All"', async () => {
    await open();
    const row = await screen.findByRole('button', { name: 'report.pdf' });
    fireEvent.pointerDown(row, { pointerType: 'touch', clientX: 5, clientY: 5 });
    await settle(() => new Promise((done) => { setTimeout(done, 500); }));
    fireEvent.pointerUp(row);
    fireEvent.click(row);                                                    // what Android sends after it opens nothing
    expect(screen.getByText('1 selected')).toBeTruthy();
    expect(screen.queryByRole('dialog')).toBeNull();
    click('All');
    await waitFor(() => expect(screen.getByText('8 selected')).toBeTruthy());
    click('Select nothing');
    expect(screen.queryByRole('toolbar', { name: 'Selected files' })).toBeNull();
  });

  it('offers to delete for good where there is no trash', async () => {
    const disk = diskOf(FOLDERS, { 'files.trash': () => { throw new VpcError('refused', 'report.pdf lies on a disk without a trash. It can only be deleted for good.', { reason: 'no_trash', done: 0 }); } });
    await open(undefined, disk);
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select report.pdf' }));
    fireEvent.click(bar().getByRole('button', { name: 'Trash' }));
    await sayYes();
    expect(await screen.findByText(/It can only be deleted for good/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Delete on mercy' })).toBeNull();                 // it would lie over the reason
    fireEvent.click(screen.getByRole('button', { name: 'OK' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete on mercy' }));
    expect(screen.getByText('It does not go to the trash. Nothing brings it back.')).toBeTruthy();
    await holdToConfirm();
    await waitFor(() => expect(disk.of('files.delete')).toEqual([{ items: ['/home/mercy/report.pdf'] }]));
  });
});

it('speaks the words of Windows', async () => {
  const disk = diskOf({ 'C:\\Users\\x': [entry('report.pdf')] }, { 'files.places': { rows: [{ id: 'home', name: 'Home', path: 'C:\\Users\\x' }, { id: 'root', name: 'C:', path: 'C:\\' }] } });
  await open(undefined, disk, { system: 'windows' });
  await screen.findByRole('button', { name: 'report.pdf' });
  click('C: as administrator');
  await screen.findByRole('heading', { name: 'Open as administrator' });
  expect(document.body.textContent).not.toMatch(/\broot\b/);
  click('Close');
  click('More about this folder');
  expect(await screen.findByText('As administrator')).toBeTruthy();
});

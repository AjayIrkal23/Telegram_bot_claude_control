import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { currentPath, startNav } from '../../core/state/nav.ts';
import { holdToConfirm, renderApp, sayYes, type RenderAreaOptions } from '../../core/testing.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { brief } from './lib/refs.ts';
import { diskOf, entry, HOME } from './testing/disk.ts';

/** A folder at the edges: strange names, a lock in the middle, an answer that comes too late, a place that is hard to reach. */
beforeAll(() => startNav([]));
beforeEach(() => { localStorage.clear(); forgetPlaces(); vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 390); });
afterEach(() => vi.restoreAllMocks());

const FOLDERS = { '/home/mercy': HOME, '/home/mercy/CODE_FILES': [entry('todo.md')], '/': [entry('home'), entry('mnt')], '/mnt': [entry('stick')], '/etc': [entry('ssh')], '/mnt/backup': [entry('2025')] };
async function open(path: string[] = ['mercy', 'files'], more: Record<string, unknown> = {}, folders: Parameters<typeof diskOf>[0] = {}, options: RenderAreaOptions = {}) {
  const disk = diskOf({ ...FOLDERS, ...folders }, more);
  const view = renderApp(path, { areas: [area], act: disk.answer, ...options });
  await screen.findByRole('button', { name: 'More about this folder' }, { timeout: 5000 });
  await settle(async () => {});
  return { ...view, disk };
}
const click = async (name: string | RegExp) => settle(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);
const press = async (name: string | RegExp) => settle(async () => { fireEvent.click(sheet().getByRole('button', { name })); });
const flip = async (name: string) => settle(async () => { fireEvent.click(sheet().getByRole('switch', { name })); });
const mark = async (...names: string[]) => { for (const name of names) fireEvent.click(await screen.findByRole('checkbox', { name: `Select ${name}` })); };
const actionsOf = async (...names: string[]) => { await mark(...names); await click('More'); await screen.findByRole('dialog'); };
const noSheet = () => waitFor(() => expect(document.querySelector('dialog[open]:not([data-closing])')).toBeNull());

describe('when the lock strikes', () => {
  it('takes an open sheet with what it shows of the disk off the page, and brings it back after the unlock', async () => {
    const { link } = await open(undefined, { 'files.read': { text: 'a private line\n', size: 15, binary: false } });
    await click('notes.txt');
    await waitFor(() => expect(sheet().getByRole('log').textContent).toContain('a private line'));
    await settle(async () => link.set({ unlocked: false }));
    expect(document.body.textContent).not.toContain('a private line');
    await settle(async () => link.set({ unlocked: true }));
    await waitFor(() => expect(sheet().getByRole('log').textContent).toContain('a private line'));
  });

  it('leaves the sheet that waits for files of his phone: he may be choosing them just now', async () => {
    const { link } = await open();
    await click('Add files or a folder');
    await settle(async () => link.set({ unlocked: false }));
    expect(screen.getByLabelText('Files to send')).toBeTruthy();
  });

  it('leaves the line of the folder on a phone, also when he was searching, and no button that does nothing', async () => {
    const { link } = await open();
    await click('Search here');
    expect(screen.getByRole('heading', { name: 'Home' })).toBeTruthy();                // without it the line of the PC would stand there, as high and with a search of its own
    expect(screen.queryByRole('navigation', { name: 'Places' })).toBeNull();
    await settle(async () => link.set({ unlocked: false }));
    expect(screen.getByRole('heading', { name: 'Home' })).toBeTruthy();
    for (const name of ['Search here', 'More about this folder', 'Add files or a folder']) expect(screen.queryByRole('button', { name })).toBeNull();
  });
});

describe('what he has marked', () => {
  it('holds nothing that he cannot see: hidden files leave it when they are hidden again', async () => {
    const { disk } = await open(undefined, { 'files.trash': { done: 1 } });
    const hidden = async () => { await click('More about this folder'); await flip('Hidden files'); await press('Close'); await noSheet(); };
    await hidden();
    await mark('.config', 'report.pdf');
    expect(screen.getByText('2 selected')).toBeTruthy();
    await hidden();
    expect(await screen.findByText('1 selected')).toBeTruthy();
    await settle(async () => { fireEvent.click(within(screen.getByRole('toolbar')).getByRole('button', { name: 'Trash' })); });
    await sayYes();
    await waitFor(() => expect(disk.of('files.trash')).toEqual([{ items: ['/home/mercy/report.pdf'] }]));
  });

  it('forgets what somebody else has taken away meanwhile', async () => {
    let files = [entry('a.txt'), entry('b.txt')];
    await open(undefined, {}, { '/home/mercy': () => files });
    await mark('a.txt', 'b.txt');
    files = [entry('b.txt')];
    await settle(async () => { document.dispatchEvent(new Event('visibilitychange')); });
    expect(await screen.findByText('1 selected')).toBeTruthy();
  });

  it('is never filled with the files of a folder that he has left', async () => {
    // More than one page: there the list does not know every name, so it cannot tell what is not in it.
    const real = diskOf({ ...FOLDERS, '/home/mercy/CODE_FILES': Array.from({ length: 300 }, (_, i) => entry(`a${i + 100}.md`)) });
    let slow: Promise<void> | null = null;
    let go = () => {};
    await open(['mercy', 'files', 'at', '/home/mercy'], { 'files.list': async (args: any) => { const answer = real.answer('files.list', args); if (args.path === '/home/mercy') await slow; return answer; } });
    await screen.findByRole('button', { name: 'CODE_FILES, folder' });
    slow = new Promise((done) => { go = done; });
    await click('More about this folder');
    await press('Select everything');
    await click('CODE_FILES, folder');
    await screen.findByRole('button', { name: 'a100.md' });
    await settle(async () => { go(); await new Promise((done) => { setTimeout(done, 50); }); });
    expect(screen.queryByText(/selected$/)).toBeNull();
  });
});

describe('the name that has to be typed', () => {
  const removes = async (disk: ReturnType<typeof diskOf>) => { await press('Delete on mercy'); await holdToConfirm(); await waitFor(() => expect(disk.of('files.delete')).toHaveLength(1)); return disk.of('files.delete')[0]; };
  const typed = (label: RegExp, value: string) => fireEvent.change(sheet().getByLabelText(label), { target: { value } });

  it('is that of a folder from a Mac too, whose é is two signs and that of a keyboard one', async () => {
    const { disk } = await open(undefined, {}, { '/home/mercy': [entry('cafe\u0301')] });
    await actionsOf('cafe\u0301');
    await press('Delete for good');
    typed(/^Type /, 'caf\u00e9');
    expect((await removes(disk)).items).toEqual(['/home/mercy/cafe\u0301']);
  });

  it.each(['old\u202fbuild', 'two  spaces', 'end '])('stands there already for "%s", whose spaces nobody can see', async (name) => {
    const { disk } = await open(undefined, {}, { '/home/mercy': [entry(name)] });
    fireEvent.click((await screen.findAllByRole('checkbox'))[0]);
    await click('More');
    await press('Delete for good');
    expect(await removes(disk)).toEqual({ items: [`/home/mercy/${name}`], typed: name });
  });

  it('is that of the folder which the PC takes for the first: names that are no text come after the others', async () => {
    const { disk } = await open();
    await actionsOf('caf\ufffd', 'photos');
    await press('Delete for good');
    typed(/^Type photos/, 'photos');
    expect(await removes(disk)).toEqual({ items: ['/home/mercy/photos'], items_b: ['L2hvbWUvbWVyY3kvY2Fm6Q'], typed: 'photos' });
  });

  it('is the one that the PC asks for, when the first folder went into the trash and the next one could not', async () => {
    let gone = false;
    const { disk } = await open(undefined, {
      'files.trash': () => { gone = true; throw new VpcError('refused', 'photos has a name that is too long for the trash.', { reason: 'no_trash', done: 1 }); },
      'files.delete': ({ typed: name }: any) => { if (gone && name !== 'photos') throw new VpcError('refused', 'Type photos to confirm.', { reason: 'typed', name: 'photos' }); return { done: 1 }; },
    });
    await actionsOf('CODE_FILES', 'photos');
    await press('Trash');
    await sayYes();
    await waitFor(() => expect(sheet().getByText(/too long for the trash/)).toBeTruthy());
    await press('OK');
    await waitFor(() => expect(sheet().getByLabelText(/^Type CODE_FILES/)).toBeTruthy());
    typed(/^Type CODE_FILES/, 'CODE_FILES');
    await removes(disk);
    await waitFor(() => expect(sheet().getByText('Type photos to confirm.')).toBeTruthy());        // the refusal, above the sheet
    await press('OK');
    await waitFor(() => expect(sheet().getByLabelText(/^Type photos/)).toBeTruthy());
    typed(/^Type photos/, 'photos');
    await press('Delete on mercy');
    await holdToConfirm();
    await waitFor(() => expect(disk.of('files.delete').at(-1)).toMatchObject({ typed: 'photos' }));
    await waitFor(() => expect(screen.queryByLabelText(/^Type /)).toBeNull());
  });

  it('can be given for everything inside a folder whose name nobody can type', async () => {
    const { disk } = await open();
    await actionsOf('caf\ufffd');
    await press('Permissions');
    await sheet().findByLabelText('As a number');
    await flip('Everything inside too');
    await press('Change');
    await sayYes();
    await waitFor(() => expect(disk.of('files.chmod')).toMatchObject([{ recursive: true, typed: 'caf\ufffd' }]));
  });
});

it('stays where he is when the PC finds out too late where a link leads that he tapped before', async () => {
  let found = () => {};
  const backup = new Promise<void>((done) => { found = done; });
  await open(undefined, { 'files.list': async (args: any) => { if (args.path === '/home/mercy/backup') await backup; return diskOf({ ...FOLDERS, '/home/mercy/backup': [] }).answer('files.list', args); } });
  fireEvent.click(await screen.findByRole('button', { name: 'backup' }));
  await click('CODE_FILES, folder');
  await settle(async () => { found(); await new Promise((done) => { setTimeout(done, 50); }); });
  expect(currentPath()).toEqual(['mercy', 'files', 'at', '/home/mercy/CODE_FILES']);
});

it('offers no permissions for a link, which has none: the PC would change nothing and say "Done."', async () => {
  await open();
  await actionsOf('backup');
  expect(sheet().queryByRole('button', { name: 'Permissions' })).toBeNull();
});

describe('where something goes', () => {
  it('can be any folder that he may open, also one outside his home, and one behind a link', async () => {
    const { disk } = await open(undefined, {}, { '/home/mercy': [...HOME, entry('latest.log', { type: 'link', target: '/var/log/a.log' })], '/home/mercy/backup': [entry('2025')], '/home/mercy/backup/2025': [] });
    await actionsOf('report.pdf');
    await press('Copy');
    await press('/');
    expect(sheet().queryByRole('checkbox')).toBeNull();                                // nothing is selected here: an icon opens its folder too
    await press('mnt, folder');
    await press('stick, folder');
    expect(disk.of('files.list').at(-1)).toMatchObject({ path: '/mnt/stick' });
    await press('Home');
    expect(sheet().queryByRole('button', { name: 'latest.log' })).toBeNull();           // by its name it leads to a file
    await press('backup');
    await press('2025, folder');
    expect(disk.of('files.list').at(-1)).toMatchObject({ path: '/home/mercy/backup/2025' });
    expect(currentPath()).toEqual(['mercy', 'files']);
  });

  it('says of a link that leads to a file that it is no folder, not that it is gone', async () => {
    await open(undefined, { 'files.list': (args: any) => {
      if (args.path === '/home/mercy/backup') throw new VpcError('not_found', 'That is not a folder.', { reason: 'gone' });
      return diskOf(FOLDERS).answer('files.list', args);
    } });
    await actionsOf('report.pdf');
    await press('Copy');
    await press('backup');
    expect(sheet().getByText('That is not a folder.')).toBeTruthy();
    await press('Open the folder above');
    expect(sheet().getByRole('button', { name: 'photos, folder' })).toBeTruthy();
  });

  it('is above a closed folder by its bytes, when the text cannot say them', async () => {
    const { disk } = await open(['mercy', 'files', 'at', '/home/mercy/caf\ufffd/old', 'L2hvbWUvbWVyY3kvY2Fm6S9vbGQ']);
    await click('Open the folder above');
    await waitFor(() => expect(disk.of('files.list').at(-1)).toMatchObject({ path_b: 'L2hvbWUvbWVyY3kvY2Fm6Q' }));
  });
});

it('takes the frame for files that he holds over the list away with them, also when the row below them has gone meanwhile', async () => {
  let files = [entry('photos'), entry('a.txt')];
  await open(undefined, {}, { '/home/mercy': () => files });
  const list = await screen.findByRole('list', { name: 'Files in Home' });
  const box = list.closest<HTMLElement>('[class*=folder]')!;
  const held = { dataTransfer: { types: ['Files'], dropEffect: 'none' } };
  fireEvent.dragEnter(screen.getByRole('button', { name: 'photos, folder' }), held);
  fireEvent.dragOver(screen.getByRole('button', { name: 'photos, folder' }), held);
  expect(document.querySelector('[data-aimed]')).toBeTruthy();
  files = [entry('a.txt')];
  await settle(async () => { document.dispatchEvent(new Event('visibilitychange')); });
  await waitFor(() => expect(screen.queryByRole('button', { name: 'photos, folder' })).toBeNull());
  fireEvent.dragEnter(box, held);
  fireEvent.dragOver(box, held);
  expect(box.hasAttribute('data-over')).toBe(true);
  fireEvent.dragLeave(box, held);
  expect(box.hasAttribute('data-over')).toBe(false);
});

it('cuts no emoji of a long name in two', () => {
  expect(brief('\u{1F3A5}'.repeat(80))).toBe(`${'\u{1F3A5}'.repeat(36)}…${'\u{1F3A5}'.repeat(16)}`);
});

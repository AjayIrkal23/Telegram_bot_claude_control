import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { setPref } from '../../../core/index.ts';
import { currentPath, go } from '../../../core/state/nav.ts';
import { BOTH } from '../lib/pane.ts';
import type { Row } from './types.ts';
import { emptyQueue, mark, openApp, row, sheet, type Pcs } from './testing/page.tsx';

let width = 390;
beforeEach(() => { width = 390; vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width); });
afterEach(async () => { await emptyQueue(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const press = async (name: string | RegExp, inside: { getByRole: typeof screen.getByRole } = screen) => settle(async () => { fireEvent.click(inside.getByRole('button', { name })); });
const strip = () => within(screen.getByRole('region', { name: 'Transfers' }));
const names = (pcs: Pcs): string[] => pcs.girni.of('files.upload').map(({ name }) => name);
const card = async () => within(await screen.findByRole('region', { name: 'mercy to girni' }));

/** The source hears of the copy as `vpc/agent/transfercopy.py` does, and its list says what `answer` gives. */
function source(pcs: Pcs, answer: (query: URLSearchParams) => Response | Promise<Response> = (query) => Response.json({ id: query.get('copy') })) {
  const told: URL[] = [];
  pcs.mercy.more['files.download'] = () => ({ url: `/dl/D${told.length}`, name: 'x', id: 'd' });
  vi.stubGlobal('fetch', vi.fn(async (address: string) => { const url = new URL(address); told.push(url); return answer(url.searchParams); }));
  const says = async (more: Partial<Row>) => settle(async () => pcs.links.mercy.tell('transfers', { rows: [row({ id: told.at(-1)!.searchParams.get('copy')!, dir: 'down', peer: 'girni', state: 'running', folder: '/home/mercy', ended: undefined, over: '0', files_done: 0, ...more })] }));
  return { told, says };
}
/** Selects them on mercy and says that they should go to Downloads on girni. */
async function copyOver(...files: string[]): Promise<void> {
  await mark(...files);
  await press('Copy to girni');
  await waitFor(() => expect(sheet().getByText('Copy to Downloads').closest('button')).toHaveProperty('disabled', false));
  await settle(async () => { fireEvent.click(sheet().getByText('Copy to Downloads')); });
}

describe('from one PC to the other', () => {
  it('hands the source the name of the target and its tokens, never an address', async () => {
    const pcs = await openApp(['mercy', 'files']);
    const { told } = source(pcs);
    await copyOver('report.pdf', 'photos', 'backup');
    await waitFor(() => expect(told).toHaveLength(1));
    expect(pcs.girni.of('files.mkdir').map(({ path }) => path)).toEqual(['/home/mercy/Downloads/photos', '/home/mercy/Downloads/photos/raw']);
    expect(pcs.girni.of('files.upload').map(({ dir, name, size, overwrite }) => [dir, name, size, overwrite])).toEqual([
      ['/home/mercy/Downloads/photos/raw', 'c.raw', 30, false], ['/home/mercy/Downloads/photos', 'a.jpg', 10, false], ['/home/mercy/Downloads/photos', 'b.jpg', 20, false],
      ['/home/mercy/Downloads', 'report.pdf', 2_202_010, false]].sort((a, b) => names(pcs).indexOf(String(a[1])) - names(pcs).indexOf(String(b[1]))));
    const [url] = told;
    expect([url.origin, url.pathname]).toEqual(['https://pc.docketrun.in', '/dl/D0']);
    expect([...url.searchParams.keys()].sort()).toEqual(['all', 'at', 'copy', 'of', 'to', 'up']);
    expect([url.searchParams.get('to'), url.searchParams.get('of'), url.searchParams.get('all')]).toEqual(['girni', '4', String(2_202_010 + 60)]);
    expect(url.searchParams.get('up')).toMatch(/^user\d+(\.user\d+){3}$/);                       // four tokens, nothing with a slash
  });

  it('shows on every page what the source says, and what was left out', async () => {
    const pcs = await openApp(['mercy', 'files']);
    const { told, says } = source(pcs);
    await copyOver('report.pdf', 'notes.txt', 'backup');
    await waitFor(() => expect(told).toHaveLength(1));
    await says({ size: 2_202_822, done: 1_101_035, files: 2, files_done: 1, over: '1', now: 'report.pdf' });
    await settle(async () => go(['mercy', 'overview']));
    expect(strip().getByText('1 of 2 files on girni')).toBeTruthy();
    expect(strip().getByText('report.pdf, 1.1 MB of 2.1 MB')).toBeTruthy();
    await settle(async () => go(['mercy', 'files', 'transfers']));
    expect((await card()).getByText('mercy sends it by itself. You can close the app.')).toBeTruthy();
    fireEvent.click((await card()).getByText('1 left out'));
    expect((await card()).getByText('/home/mercy/backup: a link is not followed')).toBeTruthy();
    await says({ size: 2_202_822, done: 2_202_822, files: 2, files_done: 2, over: '3', state: 'done' });
    expect(await screen.findByText('on girni')).toBeTruthy();
  });

  it('asks before anything leaves when names are taken over there, and overwrites nothing without his word', async () => {
    const pcs = await openApp(['mercy', 'files'], { before: ({ girni }) => { girni.files.set('/home/mercy/Downloads/report.pdf', new Uint8Array([1])); } });
    const { told } = source(pcs);
    await copyOver('report.pdf', 'notes.txt');
    await screen.findByText('report.pdf is there already');
    expect(told).toEqual([]);
    await press('Keep both', sheet());
    await waitFor(() => expect(told).toHaveLength(1));
    expect(names(pcs)).toContain('report (2).pdf');
    expect(pcs.girni.of('files.upload').every(({ overwrite }) => overwrite === false)).toBe(true);
  });

  it('asks again with the same number when the answer got lost, so that no second copy begins', async () => {
    const pcs = await openApp(['mercy', 'files']);
    let lost = 1;
    const { told } = source(pcs, (query) => { if (lost) { lost -= 1; throw new TypeError('Failed to fetch'); } return Response.json({ id: query.get('copy') }); });
    await copyOver('notes.txt');
    // The line is back: it goes on at once, and the test does not wait for the pause.
    await waitFor(() => { window.dispatchEvent(new Event('online')); expect(told).toHaveLength(2); });
    expect(told[0].searchParams.get('copy')).toBe(told[1].searchParams.get('copy'));
    expect(told[0].searchParams.get('up')).toBe(told[1].searchParams.get('up'));
  });

  it('pauses, and hands over only what is not there yet when it goes on', async () => {
    const pcs = await openApp(['mercy', 'files']);
    const { told, says } = source(pcs);
    await copyOver('report.pdf', 'notes.txt', 'film.mp4');
    await waitFor(() => expect(told).toHaveLength(1));
    const first = names(pcs);
    await says({ files: 3, files_done: 1, over: '2', size: 3000, done: 1000 });                  // the second one is there
    await settle(async () => go(['mercy', 'files', 'transfers']));
    await press('Pause the copy', await card());
    expect(pcs.mercy.of('transfers.cancel')).toEqual([{ id: told[0].searchParams.get('copy') }]);
    expect(screen.getByText('Paused')).toBeTruthy();
    await press('Go on with the copy', await card());
    await waitFor(() => expect(told).toHaveLength(2));
    expect(told[1].searchParams.get('of')).toBe('2');
    expect(names(pcs).slice(3)).toEqual([first[0], first[2]]);
    const copies = told.map(({ searchParams }) => ({ id: searchParams.get('copy') }));
    expect(copies[0]).not.toEqual(copies[1]);
    await press('Stop the copy', await card());
    await waitFor(() => expect(pcs.girni.of('transfers.cancel')).toEqual(copies));                // what lies over there of both goes too
  });

  it('says which file did not get there and why, and takes only that one again', async () => {
    const pcs = await openApp(['mercy', 'files']);
    const { told, says } = source(pcs);
    await copyOver('report.pdf', 'notes.txt');
    await waitFor(() => expect(told).toHaveLength(1));
    const [, second] = names(pcs);
    await says({ files: 2, files_done: 1, over: '1', state: 'failed', code: 'changed', left: [[1, 'changed']] });
    await settle(async () => go(['mercy', 'files', 'transfers']));
    expect((await card()).getByText(second)).toBeTruthy();
    expect((await card()).getAllByText('It changed while it was copied.').length).toBeGreaterThan(0);
    await press('Try the copy again', await card());
    await waitFor(() => expect(told).toHaveLength(2));
    expect(names(pcs).slice(2)).toEqual([second]);
  });

  it('is refused before it begins when there is no room', async () => {
    const pcs = await openApp(['mercy', 'files'], { before: ({ girni }) => { girni.free = 5; } });
    const { told } = source(pcs);
    await copyOver('notes.txt');
    await waitFor(() => expect(strip().getByText('Not enough room on girni')).toBeTruthy());
    expect(strip().getByText('812 B to send, 5 B free.')).toBeTruthy();
    expect([told, pcs.girni.of('files.upload')]).toEqual([[], []]);
  });

  it('wants the PIN of the other PC first, and is not offered as root', async () => {
    const pcs = await openApp(['mercy', 'files']);
    pcs.links.girni.set({ unlocked: false });
    await mark('notes.txt');
    await press('Copy to girni');
    expect(sheet().getByText('girni is locked.')).toBeTruthy();
    expect(sheet().getByRole('button', { name: 'Unlock girni' })).toBeTruthy();
    await press('Close', sheet());
    await settle(async () => go(['mercy', 'files', 'root', '/home/mercy']));
    await mark('notes.txt');
    expect(screen.queryByRole('button', { name: 'Copy to girni' })).toBeNull();
  });
});

describe('both PCs side by side', () => {
  beforeEach(() => { width = 1440; setPref(BOTH, true); });                 // what one test has set would hold for the next

  it('stand on a computer in their order, each half walks for itself, and a copy goes into the folder on view there', async () => {
    const pcs = await openApp(['girni', 'files']);
    const { told } = source(pcs);
    const halves = () => [...document.querySelectorAll('header h1')].map((name) => within(name.closest('header')!.parentElement!));
    await waitFor(() => expect(halves()).toHaveLength(2), { timeout: 5000 });
    fireEvent.click(await halves()[1].findByLabelText('photos, folder'));
    await waitFor(() => expect(currentPath()).toEqual(['girni', 'files', 'at', '/home/mercy/photos']));
    fireEvent.click(await halves()[0].findByLabelText('Select notes.txt'));
    fireEvent.click(await screen.findByText('Copy to girni'));
    await waitFor(() => expect(told).toHaveLength(1));
    expect(pcs.girni.of('files.upload')).toMatchObject([{ dir: '/home/mercy/photos', name: 'notes.txt' }]);
    expect(currentPath()).toEqual(['girni', 'files', 'at', '/home/mercy/photos']);
  });

  it('do not open the unlock sheet of the other one by themselves, and can be one again', async () => {
    await openApp(['mercy', 'files'], { before: ({ links }) => links.girni.set({ unlocked: false }) });
    expect(await screen.findByText('girni is locked.', undefined, { timeout: 5000 })).toBeTruthy();
    expect(screen.queryByRole('dialog')).toBeNull();
    await press('More about this folder');
    await settle(async () => { fireEvent.click(sheet().getByRole('switch', { name: 'Both PCs side by side' })); });
    await waitFor(() => expect(screen.queryByText('girni is locked.')).toBeNull());
  });

  it('meet at an edge that he can move, which stays within its bounds and is kept', async () => {
    const edge = () => screen.findByLabelText('Width of the lists', undefined, { timeout: 5000 });
    const at = async () => (await edge()).getAttribute('aria-valuenow');
    const right = async () => { const it_ = await edge(); await settle(async () => { fireEvent.keyDown(it_, { key: 'ArrowRight' }); }); };
    const first = await openApp(['mercy', 'files']);
    expect(await at()).toBe('50');
    await right();
    expect(await at()).toBe('55');
    first.unmount();
    await openApp(['mercy', 'files']);
    expect(await at()).toBe('55');
    for (let i = 0; i < 5; i += 1) await right();
    expect(await at()).toBe('70');
    const now = await edge();
    await settle(async () => { fireEvent.doubleClick(now); });
    expect(await at()).toBe('50');
  });
});

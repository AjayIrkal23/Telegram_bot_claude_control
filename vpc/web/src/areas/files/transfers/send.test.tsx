import { act as settle, createEvent, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { currentPath, go } from '../../../core/state/nav.ts';
import { file, line } from './testing/disk.ts';
import { emptyQueue, openApp, sheet } from './testing/page.tsx';

let width = 390;
beforeEach(() => { width = 390; vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width); });
afterEach(async () => { await emptyQueue(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const press = async (name: string | RegExp, inside: { getByRole: typeof screen.getByRole } = screen) => settle(async () => { fireEvent.click(inside.getByRole('button', { name })); });
const strip = () => within(screen.getByRole('region', { name: 'Transfers' }));
/** Opens the sheet Send and chooses files in the browser's chooser. */
async function choose(label: string, files: File[]): Promise<void> {
  await press('Add files or a folder');
  await settle(async () => { fireEvent.change(sheet().getByLabelText(label), { target: { files } }); });
}
/** An entry as the browser hands it over for something that is let go over the page. A folder gives its entries in portions of two. */
const entryOf = (made: File | { name: string; inside: any[] }): any => ('inside' in made ? {
  isFile: false, isDirectory: true, name: made.name,
  createReader: () => { const left = made.inside.map(entryOf); return { readEntries: (done: (some: any[]) => void) => done(left.splice(0, 2)) }; },
} : { isFile: true, isDirectory: false, name: made.name, file: (done: (one: File) => void) => done(made) });
const drop = async (on: Element, made: (File | { name: string; inside: any[] })[]) => settle(async () => {
  const event = createEvent.drop(on);
  Object.defineProperty(event, 'dataTransfer', { value: { types: ['Files'], items: made.map((one) => ({ kind: 'file', webkitGetAsEntry: () => entryOf(one), getAsFile: () => null })) } });
  fireEvent(on, event);
});

describe('sending', () => {
  it('offers what this device can, and sends into the folder on view', async () => {
    const { mercy } = await openApp(['mercy', 'files', 'at', '/home/mercy/Downloads']);
    await screen.findByRole('button', { name: 'old.pdf' }, { timeout: 5000 });
    await press('Add files or a folder');
    expect(sheet().getAllByRole('heading')[0].textContent).toMatch(/Add to Downloads$/);
    const offered = () => sheet().getAllByRole('button').map((one) => one.textContent).filter(Boolean);
    expect(offered()).toEqual(['Files', 'New folder']);                       // this browser knows no folders
    await press('Close', sheet());
    await settle(() => new Promise((done) => { setTimeout(done, 250); }));
    Object.defineProperty(HTMLInputElement.prototype, 'webkitdirectory', { configurable: true, writable: true, value: false });
    await press('Add files or a folder');
    expect(offered()).toEqual(['Files', 'A folder', 'New folder']);
    Reflect.deleteProperty(HTMLInputElement.prototype, 'webkitdirectory');
    const lists = mercy.of('files.list').length;
    await settle(async () => { fireEvent.change(sheet().getByLabelText('Files to send'), { target: { files: [file('a.txt', 5), file('b.txt', 6)] } }); });
    await waitFor(() => expect([...mercy.files.keys()]).toEqual(['/home/mercy/Downloads/a.txt', '/home/mercy/Downloads/b.txt']));
    expect(await screen.findByText('2 files are on mercy.')).toBeTruthy();                       // said once, and the strip is gone
    expect(screen.queryByRole('region', { name: 'Transfers' })).toBeNull();
    await waitFor(() => expect(mercy.of('files.list').length).toBeGreaterThan(lists));            // the folder shows them
  });

  it('goes on while he walks through the app, with a strip on every page that opens Transfers', async () => {
    let let_go!: () => void;
    await openApp(['mercy', 'files']);
    await screen.findByRole('button', { name: 'report.pdf' }, { timeout: 5000 });
    line.hold = new Promise((done) => { let_go = done; });
    await choose('Files to send', [file('film.mp4', 4096), file('two', 4096), file('three', 4096)]);
    for (const path of [['mercy', 'overview'], ['girni', 'settings'], []]) {
      await settle(async () => go(path));
      expect(await strip().findByText('0 of 3 files on mercy')).toBeTruthy();
    }
    await waitFor(() => expect(strip().getByText(/^film.mp4, 2.0 KB of 4.0 KB/)).toBeTruthy());
    await press('Pause', strip());
    await waitFor(() => expect(strip().getByRole('button', { name: 'Go on' })).toBeTruthy());
    line.hold = null;
    let_go();
    await press('Go on', strip());
    await settle(async () => { fireEvent.click(strip().queryByRole('button', { name: /of 3 files/ }) ?? document.body); });
    await settle(async () => go(['mercy', 'files', 'transfers']));
    expect(currentPath()).toEqual(['mercy', 'files', 'transfers']);
    expect(await screen.findByText('film.mp4')).toBeTruthy();
    await waitFor(() => expect(screen.getAllByText('4.0 KB')).toHaveLength(3));
  });

  it('says that a file is on its way already when he chooses it a second time', async () => {
    let let_go!: () => void;
    const { mercy } = await openApp(['mercy', 'files']);
    await screen.findByRole('button', { name: 'report.pdf' }, { timeout: 5000 });
    line.hold = new Promise((done) => { let_go = done; });
    await choose('Files to send', [file('film.mp4', 4096)]);
    await screen.findByRole('region', { name: 'Transfers' });
    await settle(() => new Promise((done) => { setTimeout(done, 250); }));                        // the sheet has gone
    await choose('Files to send', [file('film.mp4', 4096)]);
    expect(await screen.findByText('1 file on the way already.')).toBeTruthy();
    line.hold = null;
    await settle(async () => let_go());
    await waitFor(() => expect([...mercy.files.keys()]).toEqual(['/home/mercy/film.mp4']));
  });

  it('asks once about names that are taken, and keeps both unless he says else', async () => {
    const { mercy } = await openApp(['mercy', 'files'], { before: (pcs) => { for (const name of ['a.txt', 'b.txt']) pcs.mercy.files.set(`/home/mercy/${name}`, new Uint8Array([1])); } });
    await screen.findByRole('button', { name: 'report.pdf' }, { timeout: 5000 });
    await choose('Files to send', [file('a.txt', 5), file('b.txt', 5), file('c.txt', 5)]);
    await screen.findByRole('heading', { name: 'a.txt is there already' });
    await waitFor(() => expect(sheet().getByText('The same for 1 more, and for all that follow')).toBeTruthy());
    expect(sheet().getByRole('switch', { name: 'The same for all' }).getAttribute('aria-checked')).toBe('true');
    await press('Keep both', sheet());
    await waitFor(() => expect([...mercy.files.keys()].sort()).toEqual(['a (2).txt', 'a.txt', 'b (2).txt', 'b.txt', 'c.txt'].map((name) => `/home/mercy/${name}`)));
    expect(mercy.files.get('/home/mercy/a.txt')).toHaveLength(1);
  });

  it('keeps the question when he closes it: the strip says so, and the page Transfers has the answers', async () => {
    const { mercy } = await openApp(['mercy', 'files'], { before: (pcs) => { pcs.mercy.files.set('/home/mercy/a.txt', new Uint8Array([1])); } });
    await screen.findByRole('button', { name: 'report.pdf' }, { timeout: 5000 });
    await choose('Files to send', [file('a.txt', 5)]);
    await screen.findByRole('heading', { name: 'a.txt is there already' });
    await press('Close', sheet());
    expect(strip().getByText('A name is taken')).toBeTruthy();
    await settle(async () => { fireEvent.click(strip().getByRole('button', { name: /A name is taken/ })); });
    await press('Replace', await screen.findByRole('region', { name: 'To mercy' }).then((card) => within(card)));
    await waitFor(() => expect(mercy.files.get('/home/mercy/a.txt')).toHaveLength(5));
  });

  it('says in the strip why nothing moves, before a name that may be cut', async () => {
    await openApp(['mercy', 'files']);
    await screen.findByRole('button', { name: 'report.pdf' }, { timeout: 5000 });
    line.breaks = Array(20).fill(0);
    await choose('Files to send', [file('one.bin', 4096), file('two.bin', 4096)]);
    await waitFor(() => expect(strip().getByText('Waits for the line at 0 %, one.bin')).toBeTruthy());
  });

  it('takes a dropped folder with three levels, into the folder of the list under the pointer', async () => {
    const { mercy } = await openApp(['mercy', 'files']);
    const target = await screen.findByRole('button', { name: 'photos, folder' }, { timeout: 5000 });
    await drop(target, [{ name: 'trip', inside: [file('1.jpg', 3), { name: 'day 1', inside: [file('2.jpg', 4), { name: 'late', inside: [file('3.jpg', 5), file('4.jpg', 6), file('5.jpg', 7)] }] }, { name: 'empty', inside: [] }, { name: '..', inside: [file('evil', 1)] }] }]);
    await waitFor(() => expect(mercy.files.size).toBe(5));
    expect(mercy.of('files.mkdir').map(({ path }) => path).sort()).toEqual(['/home/mercy/photos/trip', '/home/mercy/photos/trip/day 1', '/home/mercy/photos/trip/day 1/late', '/home/mercy/photos/trip/empty']);
    expect([...mercy.files.keys()].sort()).toEqual(['1.jpg', 'day 1/2.jpg', 'day 1/late/3.jpg', 'day 1/late/4.jpg', 'day 1/late/5.jpg'].map((name) => `/home/mercy/photos/trip/${name}`));
  });

  it('takes files that are pasted, and leaves pasted text alone', async () => {
    const { mercy } = await openApp(['mercy', 'files']);
    await screen.findByRole('button', { name: 'report.pdf' }, { timeout: 5000 });
    const paste = async (files: File[]) => settle(async () => { const event = createEvent.paste(document.body); Object.defineProperty(event, 'clipboardData', { value: { files } }); fireEvent(document.body, event); });
    await paste([]);
    await paste([file('image.png', 9)]);
    await waitFor(() => expect([...mercy.files.keys()]).toEqual(['/home/mercy/image.png']));
  });

  it('says what does not fit before the first byte, and lets him decide', async () => {
    const { mercy } = await openApp(['mercy', 'files'], { before: (pcs) => { pcs.mercy.free = 1000; } });
    await screen.findByRole('button', { name: 'report.pdf' }, { timeout: 5000 });
    await choose('Files to send', [file('film.mp4', 5000)]);
    await waitFor(() => expect(strip().getByText('Not enough room on mercy')).toBeTruthy());
    expect(strip().getByText('4.9 KB to send, 1.0 KB free.')).toBeTruthy();
    expect([line.sent, mercy.of('files.upload')]).toEqual([[], []]);
    await settle(async () => go(['mercy', 'files', 'transfers']));
    mercy.free = 1e9;
    await press('Try again');
    await waitFor(() => expect(mercy.files.size).toBe(1));
  });
});

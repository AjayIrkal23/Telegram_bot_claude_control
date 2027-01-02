import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { go } from '../../../core/state/nav.ts';
import { entry } from '../testing/disk.ts';
import { file, line } from './testing/disk.ts';
import { emptyQueue, openApp, row, sheet, type Pcs } from './testing/page.tsx';
import { card, copyOver, press, source } from './testing/source.tsx';
import { pickedFiles } from './lib/tree.ts';
import { send } from './queue/control.ts';

beforeEach(() => { vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 390); });
afterEach(async () => { await emptyQueue(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const REPORT = 2_202_010;
const transfers = () => settle(async () => go(['mercy', 'files', 'transfers']));
/** girni has files of these names already. */
const has = (...names: string[]) => ({ before: ({ girni }: Pcs) => names.forEach((name) => girni.files.set(`/home/mercy/Downloads/${name}`, new Uint8Array([1]))) });

describe('"Skip" for names that are there already', () => {
  it('says that nothing was copied when all of them stay as they are', async () => {
    const pcs = await openApp(['mercy', 'files'], has('report.pdf', 'notes.txt'));
    const { told } = source(pcs);
    await copyOver('report.pdf', 'notes.txt');
    await screen.findByText('2 of 2 are there already');
    await press('Skip', sheet());
    expect(await screen.findByText('Nothing copied: both files are on girni already.')).toBeTruthy();
    expect(screen.queryByText(/^2 files are on girni/)).toBeNull();
    expect(told).toEqual([]);
    await transfers();
    expect((await card()).getByText('Nothing copied: both files are on girni already.')).toBeTruthy();
  });

  it('counts only what was copied', async () => {
    const pcs = await openApp(['mercy', 'files'], has('report.pdf'));
    const { told, says } = source(pcs);
    await copyOver('report.pdf', 'notes.txt');
    await screen.findByText('report.pdf is there already');
    await press('Skip', sheet());
    await waitFor(() => expect(told).toHaveLength(1));
    await says({ files: 1, files_done: 1, size: 812, done: 812, over: '1', state: 'done' });
    expect(await screen.findByText('notes.txt is on girni.')).toBeTruthy();
    await transfers();
    expect((await card()).getByText('on girni, 1 was there already')).toBeTruthy();
  });
});

it('says a long name whole in the question about it, and in the title only what it is about', async () => {
  const long = `${'A report about the migration '.repeat(5)}(really final).pdf`;
  const pcs = await openApp(['mercy', 'files'], { ...has(long), folders: { '/home/mercy': [entry(long)] } });
  source(pcs);
  await copyOver(long);
  expect(await screen.findByRole('heading', { name: 'This name is taken' })).toBeTruthy();
  expect(sheet().getByText(long).tagName).toBe('B');
  expect(screen.getByRole('dialog').textContent).toContain(`${long} is in Downloads on girni already. “Keep both” gives the new one a number.`);
});

describe('a copy', () => {
  it('that is paused keeps its figure, and the file that waits its line and its bar, until it has gone on', async () => {
    const pcs = await openApp(['mercy', 'files']);
    const { told, says } = source(pcs);
    await copyOver('film.mp4', 'report.pdf');
    await waitFor(() => expect(told).toHaveLength(1));
    await says({ files: 2, size: 1_534_000_000 + REPORT, done: 700_000_000, now: 'film.mp4' });
    await transfers();
    const figures = '0 of 2, 668 MB of 1.4 GB';
    expect((await card()).getByText(figures)).toBeTruthy();
    await press('Pause the copy', await card());
    const paused = async () => { const now = await card(); return [now.queryByText(figures) !== null, now.queryByText('film.mp4') !== null, now.queryByText('Paused at 45 %') !== null, now.queryByRole('progressbar', { name: 'film.mp4' })?.getAttribute('aria-valuenow')]; };
    expect(await paused()).toEqual([true, true, true, '45']);
    await says({ files: 2, size: 1_534_000_000 + REPORT, done: 700_000_000, state: 'cancelled' });
    expect(await paused()).toEqual([true, true, true, '45']);
    await press('Go on with the copy', await card());
    await waitFor(() => expect(told).toHaveLength(2));
    await says({ files: 2, size: 1_534_000_000 + REPORT, done: 0 });               // girni has not said yet how much it has
    expect((await card()).getByText(figures)).toBeTruthy();
  });

  it('that he tries again no longer says why the last try failed, and has no arrow once all of it is there', async () => {
    const pcs = await openApp(['mercy', 'files']);
    const { told, says } = source(pcs);
    await copyOver('report.pdf', 'notes.txt');
    await waitFor(() => expect(told).toHaveLength(1));
    await says({ files: 2, files_done: 1, over: '1', state: 'failed', code: 'changed', left: [[1, 'changed']] });
    await transfers();
    expect((await card()).getByText('It changed while it was copied.')).toBeTruthy();
    let answer!: () => void;
    const held = new Promise<void>((done) => { answer = done; });
    pcs.girni.more['files.upload'] = async () => { await held; return { url: '/up/user9', offset: 0, id: 'r9' }; };
    await press('Try the copy again', await card());
    expect((await card()).queryByText('It changed while it was copied.')).toBeNull();          // girni has not answered yet
    await settle(async () => answer());
    await waitFor(() => expect(told).toHaveLength(2));
    await says({ files: 1, files_done: 1, over: '1', state: 'failed', code: 'changed' });        // whatever the source calls it
    expect((await card()).getByText('on girni')).toBeTruthy();
    expect((await card()).queryByText('It changed while it was copied.')).toBeNull();
    expect((await card()).queryByRole('button', { name: 'Try the copy again' })).toBeNull();
  });
});

describe('"Stop"', () => {
  it('of a file says that it was stopped, and "Clear" comes only with something that it can take away', async () => {
    let let_go!: () => void;
    await openApp(['mercy', 'files', 'transfers']);
    line.hold = new Promise((done) => { let_go = done; });
    await settle(async () => { send(pickedFiles(['a.jpg', 'b.jpg', 'c.jpg', 'd.jpg'].map((name) => file(name, 4096))), { pc: 'mercy', dir: { path: '/d' } }); });
    await press('Stop a.jpg', within(await screen.findByRole('region', { name: 'To mercy' })));
    expect(await screen.findByText('Stopped a.jpg.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Clear' })).toBeNull();                        // two still wait, and nothing that is over stands here
    for (const name of ['b.jpg', 'c.jpg', 'd.jpg']) await press(`Stop ${name}`);
    expect(screen.getByRole('button', { name: 'Clear' })).toBeTruthy();
    line.hold = null;
    await settle(async () => let_go());
  });

  it('of what another device sends names it, in place of "Done."', async () => {
    const pcs = await openApp(['mercy', 'files', 'transfers'], { before: ({ links }) => { links.girni.tell('transfers', { rows: [row({ id: 'g', name: 'live.bin', device: 'Laptop', state: 'running', done: 500, ended: undefined })] }); } });
    await settle(async () => { fireEvent.click(await screen.findByRole('button', { name: 'Stop live.bin' })); });
    expect(pcs.girni.of('transfers.cancel').concat(pcs.mercy.of('transfers.cancel'))).toEqual([{ id: 'g' }]);
    expect(await screen.findByText('Stopped live.bin.')).toBeTruthy();
    expect(screen.queryByText('Done.')).toBeNull();
  });
});

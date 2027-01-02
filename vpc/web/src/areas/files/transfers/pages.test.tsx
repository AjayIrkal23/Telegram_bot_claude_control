import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { currentPath, go } from '../../../core/state/nav.ts';
import * as db from './inbox/db.ts';
import { goOnShared } from './inbox/inbox.ts';
import { VpcError } from './lib/core.ts';
import { rowOf } from './lib/names.ts';
import { sumOf } from './lib/sum.ts';
import { send } from './queue/control.ts';
import { queue } from './queue/store.ts';
import { data, file } from './testing/disk.ts';
import { emptyQueue, openApp, row, sheet } from './testing/page.tsx';

vi.mock('./inbox/db.ts', () => {
  let kept: any[] = [];
  return { put: (all: any[]) => { kept = all; }, sharedFiles: async () => [...kept], keepTarget: async (all: any[], to: any) => { kept = kept.map((one) => (all.some(({ id }) => id === one.id) ? { ...one, to } : one)); },
    dropShared: async (ids: string[]) => { kept = kept.filter(({ id }) => !ids.includes(id)); } };
});
const inbox = db as unknown as { put: (all: db.Shared[]) => void; sharedFiles: () => Promise<db.Shared[]> };
const shared = (id: string, size = 5, more = {}): db.Shared => ({ id, at: Number(id), name: `photo ${id}.jpg`, type: 'image/jpeg', file: file(`photo ${id}.jpg`, size), ...more });

let width = 390;
beforeEach(() => { width = 390; inbox.put([]); vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width); });
afterEach(async () => { await emptyQueue(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const press = async (name: string | RegExp, inside: { getByRole: typeof screen.getByRole } = screen) => settle(async () => { fireEvent.click(inside.getByRole('button', { name })); });

describe('the page Transfers', () => {
  const lists = { mercy: [
    row({ id: 'u1', name: 'a.jpg', ended: 900 }), row({ id: 'u2', name: 'b.jpg', ended: 880 }), row({ id: 'z', dir: 'down', name: 'docs.zip', folder: '/home/mercy', size: undefined, done: 5000, state: 'failed', code: 'cut', ended: 800 }),
    row({ id: 'd', dir: 'down', name: 'film.mp4', state: 'waiting', done: 400, ended: undefined, started: 700 }), row({ id: 'c', name: 'Photo.jpg', via: 'chat', device: undefined, folder: '/home/mercy/Downloads/From Telegram', ended: 600 }),
    row({ id: 'k', dir: 'down', peer: 'girni', name: 'clip', files: 3, files_done: 2, state: 'failed', code: 'away', ended: 500 }),
  ], girni: [row({ id: 'k', dir: 'up', peer: 'mercy', name: 'clip', files: 3, files_done: 2, state: 'waiting', started: 500 }), row({ id: 'g', dir: 'up', name: 'live.bin', device: 'Laptop', state: 'running', done: 500, ended: undefined })] };
  const open = (girniLocked = false) => openApp(['mercy', 'files', 'transfers'], { before: ({ links }) => {
    links.mercy.tell('transfers', { rows: lists.mercy });
    links.girni.tell('transfers', { rows: lists.girni });
    if (girniLocked) links.girni.set({ unlocked: false });
  } });
  const line = (text: string | RegExp) => within(screen.getByText(text).closest('li')!);

  it('shows both PCs, both directions and the chat, each once and with what can be done', async () => {
    const { mercy } = await open();
    await screen.findByRole('region', { name: 'Earlier' }, { timeout: 5000 });
    expect(await line('2 files').findByText(/^to mercy ~\/Downloads, 2.0 KB/)).toBeTruthy();
    expect(line('docs.zip').getByText('Broke off after 4.9 KB. A zip begins anew.')).toBeTruthy();
    expect(line('docs.zip').getByText(/^from mercy ~, /)).toBeTruthy();
    expect(line('film.mp4').getByText(/^Broke off at 40 %. The browser goes on with it./)).toBeTruthy();
    expect(line('Photo.jpg').getByText(/^from the chat to mercy ~\/Downloads\/From Telegram/)).toBeTruthy();
    expect(screen.getAllByText('clip and 2 more')).toHaveLength(1);           // both PCs have noted it
    expect(line('clip and 2 more').getByText('2 of 3 came through. girni did not answer for 10 minutes.')).toBeTruthy();
    expect(line('clip and 2 more').getByText(/^mercy to girni ~\/Downloads, /)).toBeTruthy();
    const other = within(screen.getByRole('region', { name: 'To girni' }));
    expect(other.getByText('500 B of 1.0 KB, from Laptop')).toBeTruthy();
    await press('Stop live.bin', other);
    await press('Show', line('2 files'));
    expect(currentPath()).toEqual(['mercy', 'files', 'at', '/home/mercy/Downloads']);
    await settle(async () => go(['mercy', 'files', 'transfers']));
    await press('Clear');
    expect(mercy.of('transfers.clear')).toEqual([{}]);
  });

  it('asks for the PIN of a PC only when he taps, and shows the other one meanwhile', async () => {
    await open(true);
    await screen.findByRole('region', { name: 'Earlier' }, { timeout: 5000 });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByText('girni is locked')).toBeTruthy();
    await press('Unlock girni');
    expect(await screen.findByRole('dialog')).toBeTruthy();
  });

  it('says of a PC that does not answer that its list is missing', async () => {
    await openApp(['mercy', 'files', 'transfers'], { before: ({ links }) => { links.mercy.tell('transfers', { rows: lists.mercy }); links.girni.set({ state: 'offline', unlocked: false }); } });
    expect(await screen.findByText('girni does not answer', undefined, { timeout: 5000 })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Unlock girni' })).toBeNull();
    expect(screen.getByText('2 files')).toBeTruthy();
  });

  it('does not call a single file whose download the PC cut a zip', async () => {
    await openApp(['mercy', 'files', 'transfers'], { before: ({ links }) => { links.mercy.tell('transfers', { rows: [row({ id: 'p', dir: 'down', name: 'manual.pdf', state: 'failed', code: 'cut', done: 400, ended: 450 })] }); } });
    const said = within((await screen.findByText('manual.pdf', undefined, { timeout: 5000 })).closest('li')!);
    expect(said.getByText('The line broke.')).toBeTruthy();
    expect(said.queryByText(/zip/)).toBeNull();
    expect(said.getByRole('button', { name: 'Try again' })).toBeTruthy();
  });

  it('goes on with a file that he chooses again, and says when it is another one', async () => {
    const film = file('film.mp4', 5000);
    const id = await rowOf('/home/mercy/Downloads', 'film (2).mp4', 5000, film.lastModified);
    const { mercy } = await openApp(['mercy', 'files', 'transfers'], { before: ({ links, mercy: disk }) => {
      links.mercy.tell('transfers', { rows: [row({ id, name: 'film (2).mp4', size: 5000, done: 3050, state: 'waiting', ended: undefined })] });
      disk.parts.set(`/home/mercy/Downloads/film (2).mp4 5000 ${film.lastModified}`, data(5000).slice(0, 3050));
    } });
    await screen.findByText('Stopped at 61 %. Choose it again and it goes on.', undefined, { timeout: 5000 });
    const choose = async (chosen: File) => settle(async () => { fireEvent.change(screen.getByLabelText('film (2).mp4 again'), { target: { files: [chosen] } }); });
    await choose(file('other.mp4', 5000, { at: 5 }));
    const said = () => screen.getAllByRole('dialog').at(-1)!.textContent;
    await waitFor(() => expect(said()).toContain('other.mp4 is not film (2).mp4. It goes to Downloads on mercy under its own name.'));
    await press('Cancel', sheet());
    expect(mercy.of('files.upload')).toEqual([]);
    await choose(film);
    await waitFor(() => expect(mercy.files.has('/home/mercy/Downloads/film (2).mp4')).toBe(true));
    expect(await sumOf(new Blob([mercy.files.get('/home/mercy/Downloads/film (2).mp4')! as BlobPart]))).toBe(await sumOf(film));
    expect(mercy.of('files.upload')).toHaveLength(1);
    await choose(file('other.mp4', 700, { at: 5 }));
    await waitFor(() => expect(said()).toContain('other.mp4 is not film (2).mp4.'));
    await press('Send it', sheet());
    await waitFor(() => expect(mercy.files.get('/home/mercy/Downloads/other.mp4')).toHaveLength(700));
    expect(mercy.files.get('/home/mercy/Downloads/film (2).mp4')).toHaveLength(5000);
  });

  it('says of a file with the same name that it was changed since', async () => {
    const { mercy } = await openApp(['mercy', 'files', 'transfers'], { before: ({ links }) => { links.mercy.tell('transfers', { rows: [row({ id: 'w', name: 'film.mp4', done: 610, state: 'waiting', ended: undefined })] }); } });
    const field = await screen.findByLabelText('film.mp4 again', undefined, { timeout: 5000 });
    await settle(async () => { fireEvent.change(field, { target: { files: [file('film.mp4', 700)] } }); });
    expect(await screen.findByRole('heading', { name: 'This file was changed' })).toBeTruthy();
    expect(sheet().getByText(/was changed since it was stopped\. Sent now, it begins anew\.$/)).toBeTruthy();
    await press('Send it', sheet());
    await waitFor(() => expect(mercy.files.get('/home/mercy/Downloads/film.mp4')).toHaveLength(700));
  });

  it('names of a copy the folder in which it came to lie, not the one that it left', async () => {
    const copy = { id: 'k', name: 'clip', files: 3, files_done: 3, peer: 'girni' } as const;
    await openApp(['mercy', 'files', 'transfers'], { before: ({ links }) => {
      links.mercy.tell('transfers', { rows: [row({ ...copy, dir: 'down', folder: '/home/mercy/photos' })] });
      links.girni.tell('transfers', { rows: [row({ ...copy, dir: 'up', folder: '/home/mercy/Downloads' }), row({ id: 'l', name: 'b.txt', dir: 'up', state: 'failed', code: 'full', ended: 100 })] });
    } });
    await screen.findByRole('region', { name: 'Earlier' }, { timeout: 5000 });
    expect(await line('clip and 2 more').findByText(/^mercy to girni ~\/Downloads, /)).toBeTruthy();
    await press('Show', line('clip and 2 more'));
    expect(currentPath()).toEqual(['girni', 'files', 'at', '/home/mercy/Downloads']);
    await settle(async () => go(['mercy', 'files', 'transfers']));
    expect(await line('b.txt').findByRole('button', { name: 'Choose the file' })).toBeTruthy();             // one that failed can go once more
  });

  it('says that the folders of a go without a file were not made, and makes them when he tries again', async () => {
    const { mercy } = await openApp(['mercy', 'files']);
    mercy.refuse = (id) => (id === 'files.mkdir' ? new VpcError('refused', 'No permission.', { reason: 'permission' }) : null);
    await settle(async () => { send({ files: [], folders: [['trip']], left: [] }, { pc: 'mercy', dir: { path: '/home/mercy' } }); });
    expect(await within(await screen.findByRole('region', { name: 'Transfers' })).findByText('Folders were not made', undefined, { timeout: 4000 })).toBeTruthy();
    await settle(async () => go(['mercy', 'files', 'transfers']));
    const held = within(await screen.findByRole('region', { name: 'To mercy' }));
    expect(held.getByText('No permission.')).toBeTruthy();
    mercy.refuse = () => null;
    await press('Try again', held);
    await waitFor(() => expect(mercy.folders.has('/home/mercy/trip')).toBe(true));
    expect(await screen.findByText('Nothing is on its way', undefined, { timeout: 4000 })).toBeTruthy();
  });

  it('reads the folder again when folders without a file have come into it', async () => {
    const { mercy } = await openApp(['mercy', 'files']);
    await screen.findByText('report.pdf', undefined, { timeout: 5000 });
    const before = mercy.of('files.list').length;
    await settle(async () => { send({ files: [], folders: [['trip']], left: [] }, { pc: 'mercy', dir: { path: '/home/mercy' } }); });
    await waitFor(() => expect(mercy.of('files.list').length).toBeGreaterThan(before), { timeout: 3000 });
  });

  it('says so when there is nothing', async () => {
    await openApp(['mercy', 'files', 'transfers']);
    expect(await screen.findByText('Nothing is on its way', undefined, { timeout: 4000 })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Clear' })).toBeNull();
  });
});

describe('files that another app has shared', () => {
  it('are sent only after he has said where to, and are not kept afterwards', async () => {
    inbox.put([shared('1'), shared('2', 7)]);
    const { mercy, girni } = await openApp(['mercy', 'files', 'share']);
    expect(await screen.findByRole('heading', { name: 'Send 2 files' }, { timeout: 5000 })).toBeTruthy();
    inbox.put([...await inbox.sharedFiles(), shared('3')]);
    await settle(async () => { window.dispatchEvent(new Event('focus')); });
    expect(await screen.findByRole('heading', { name: 'Send 3 files' })).toBeTruthy();              // shared once more before he answered
    expect([mercy.files.size, girni.files.size, mercy.of('files.upload')]).toEqual([0, 0, []]);
    await settle(async () => { fireEvent.click(screen.getByRole('tab', { name: 'girni' })); });
    await press('Send to Downloads on girni');
    await waitFor(() => expect([...girni.files.keys()]).toEqual(['1', '2', '3'].map((id) => `/home/mercy/Downloads/photo ${id}.jpg`)));
    expect(currentPath()).toEqual(['girni', 'files', 'transfers']);
    await waitFor(async () => expect(await inbox.sharedFiles()).toEqual([]));
  });

  it('remember where the last ones went', async () => {
    localStorage.setItem('vpc-sent-to', JSON.stringify({ pc: 'girni', folders: { girni: [{ path: '/home/mercy/photos' }] } }));
    inbox.put([shared('1')]);
    await openApp(['mercy', 'files', 'share']);
    expect(await screen.findByRole('button', { name: 'Send to photos on girni' }, { timeout: 5000 })).toBeTruthy();
    // Only another folder than the chosen one is a button: a press on that one would change nothing.
    const folders = within(screen.getByRole('group', { name: 'Folder on girni' }));
    const buttons = () => folders.getAllByRole('button').map(({ textContent }) => textContent);
    expect([folders.getByText('~/photos').getAttribute('aria-current'), buttons()]).toEqual(['true', ['~/Downloads', 'Another folder…']]);
    await press('~/Downloads');
    expect([folders.getByText('~/Downloads').getAttribute('aria-current'), buttons()]).toEqual(['true', ['~/photos', 'Another folder…']]);
    expect(screen.getByRole('button', { name: 'Send to Downloads on girni' })).toBeTruthy();
    // The sheet only chooses, and its button says so.
    await press('Another folder…');
    await waitFor(() => expect(sheet().getByRole('button', { name: 'Choose photos' })).toHaveProperty('disabled', false));
    await press('Choose photos', sheet());
    expect(folders.getByText('~/photos').getAttribute('aria-current')).toBe('true');
    expect(currentPath()).toEqual(['mercy', 'files', 'share']);
    localStorage.setItem('vpc-sent-to', '{"pc":5,"folders":{"girni":"x"}}');
  });

  it('go on by themselves when the app was closed on the way', async () => {
    inbox.put([shared('1', 5, { to: { pc: 'mercy', dir: { path: '/d' } } }), shared('2')]);
    const { mercy } = await openApp(['mercy', 'overview']);
    await settle(async () => { await Promise.all([goOnShared(), goOnShared()]); });                  // the strip can come twice in a row
    await waitFor(() => expect([...mercy.files.keys()]).toEqual(['/d/photo 1.jpg']));
    await waitFor(async () => expect((await inbox.sharedFiles()).map(({ id }) => id)).toEqual(['2']));
    expect(queue.get().items).toHaveLength(1);
  });

  it('go on in one window of the app only', async () => {
    const held = new Set(['vpc-share:1']);                                    // by the other window, as long as it lives
    const request = async (name: string, ...more: unknown[]) => { const free = !held.has(name); held.add(name); return (more.at(-1) as (lock: object | null) => unknown)(free ? {} : null); };
    vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { locks: { request, query: async () => ({ held: [] }) } }));
    const to = { pc: 'mercy', dir: { path: '/d' } };
    inbox.put([shared('1', 5, { to }), shared('4', 5, { to })]);
    const { mercy } = await openApp(['mercy', 'overview']);
    await settle(async () => { await goOnShared(); });
    await waitFor(() => expect([...mercy.files.keys()]).toEqual(['/d/photo 4.jpg']));
    expect((await inbox.sharedFiles()).map(({ id }) => id)).toEqual(['1']);
  });

  it('may be none: it says why, and what to do', async () => {
    await openApp(['mercy', 'files', 'share']);
    expect(await screen.findByText(/^No file has come from another app/, undefined, { timeout: 5000 })).toBeTruthy();
    await press('Open Files');
    expect(currentPath()).toEqual(['mercy', 'files']);
  });

  it('can be thrown away', async () => {
    inbox.put([shared('1')]);
    await openApp(['mercy', 'files', 'share']);
    await screen.findByRole('heading', { name: 'Send 1 file' }, { timeout: 5000 });
    await press('Do not send');
    expect(await inbox.sharedFiles()).toEqual([]);
  });
});

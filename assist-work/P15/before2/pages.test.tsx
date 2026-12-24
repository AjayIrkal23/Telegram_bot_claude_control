import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { currentPath, go } from '../../../core/state/nav.ts';
import { renderArea, typePin, holdToConfirm } from '../../../core/testing.tsx';
import { ChatPage } from './ChatPage.tsx';
import * as db from './inbox/db.ts';
import { goOnShared } from './inbox/inbox.ts';
import { rowOf } from './lib/names.ts';
import { sumOf } from './lib/sum.ts';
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
    await waitFor(() => expect(sheet().getByText(/^other.mp4 is not the film \(2\).mp4 that was stopped/)).toBeTruthy());
    await press('Cancel', sheet());
    expect(mercy.of('files.upload')).toEqual([]);
    await choose(film);
    await waitFor(() => expect(mercy.files.has('/home/mercy/Downloads/film (2).mp4')).toBe(true));
    expect(await sumOf(new Blob([mercy.files.get('/home/mercy/Downloads/film (2).mp4')! as BlobPart]))).toBe(await sumOf(film));
    expect(mercy.of('files.upload')).toHaveLength(1);
  });

  it('says so when there is nothing', async () => {
    await openApp(['mercy', 'files', 'transfers']);
    expect(await screen.findByText('Nothing is on its way, and nothing was.', undefined, { timeout: 5000 })).toBeTruthy();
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
    expect(screen.getByRole('button', { name: '~/Downloads' })).toBeTruthy();
    localStorage.setItem('vpc-sent-to', '{"pc":5,"folders":{"girni":"x"}}');
  });

  it('go on by themselves when the app was closed on the way', async () => {
    inbox.put([shared('1', 5, { to: { pc: 'mercy', dir: { path: '/d' } } }), shared('2')]);
    const { mercy } = await openApp(['mercy', 'overview']);
    await settle(() => goOnShared());
    await waitFor(() => expect([...mercy.files.keys()]).toEqual(['/d/photo 1.jpg']));
    await waitFor(async () => expect((await inbox.sharedFiles()).map(({ id }) => id)).toEqual(['2']));
    expect(queue.get().items).toHaveLength(1);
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

describe('files for the chat', () => {
  it('needs the held button and the PIN each time, for the minutes that he chose', async () => {
    const act = vi.fn((id: string): unknown => (id === 'vpc.chat.files' ? { until: 1_766_460_000 } : true));
    const { link } = renderArea(<ChatPage />, { caps: { chat: true }, act });
    fireEvent.click(screen.getByRole('tab', { name: '60 min' }));
    await press('Allow it for 60 minutes');
    expect(await screen.findByText(/^Let the chat list and take files of mercy for 60 min\?/)).toBeTruthy();
    expect(link.ran).toEqual([]);
    await holdToConfirm();
    await typePin();
    await waitFor(() => expect(link.ran.at(-1)).toMatchObject({ id: 'vpc.chat.files', args: { minutes: 60 }, signed: true }));
    expect(await screen.findByText(/^The chat may take files of mercy until \d\d:\d\d\.$/)).toBeTruthy();
  });
  it('is not there on a PC without a bot', () => {
    renderArea(<ChatPage />, { caps: { chat: false } });
    expect(screen.getByText('mercy has no bot, so its files cannot go into the chat.')).toBeTruthy();
  });
});

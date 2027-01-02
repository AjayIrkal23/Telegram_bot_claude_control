import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { holdPage } from '../../../core/index.ts';
import { askedText, renderApp, renderArea, sayYes } from '../../../core/testing.tsx';
import { FolderSheet } from '../actions/FolderSheet.tsx';
import { fetchEach, fetchFiles } from '../download.ts';
import { forgetPlaces } from '../hooks/usePlaces.ts';
import area from '../index.tsx';
import { diskOf, entry } from '../testing/disk.ts';
import { sumOf } from './lib/sum.ts';
import { data, twoPcs } from './testing/disk.ts';
import { emptyQueue, mark, openApp, row, sheet } from './testing/page.tsx';

let width = 390;
beforeEach(() => { width = 390; vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width); });
afterEach(async () => { vi.useRealTimers(); await emptyQueue(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const press = async (name: string | RegExp, inside: { getByRole: typeof screen.getByRole } = screen) => settle(async () => { fireEvent.click(inside.getByRole('button', { name })); });

describe('sharing with another app of this device', () => {
  const canShare = vi.fn(({ files }: { files: File[] }) => files.every(({ name }) => !name.endsWith('.zip')));
  const share = vi.fn(async (_: { files: File[] }) => {});
  beforeEach(() => { share.mockClear(); vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { canShare, share })); });
  /** The PC gives the file with its sum in the header; `wrong` of them are damaged on the way. */
  function serve(bytes: Uint8Array, wrong = 0): void {
    let left = wrong;
    vi.stubGlobal('fetch', vi.fn(async () => {
      const sum = await sumOf(new Blob([bytes as BlobPart]));
      const sent = bytes.slice();
      if (left) { left -= 1; sent[0] ^= 1; }
      return new Response(sent as BodyInit, { headers: { 'X-Sum': sum } });
    }));
  }

  it('brings the files here, compares them, and opens the sheet of the system with a fresh tap', async () => {
    const { mercy } = await openApp(['mercy', 'files']);
    mercy.more['files.download'] = () => ({ url: '/dl/T', name: 'x', id: 'd' });
    serve(data(5000), 1);
    await mark('report.pdf');
    await press('Share…');
    await waitFor(() => expect(sheet().getByRole('alert').textContent).toBe('report.pdf arrived damaged.'));
    expect(share).not.toHaveBeenCalled();
    await press('Try again', sheet());
    await waitFor(() => expect(sheet().getByRole('button', { name: 'Share…' })).toHaveProperty('disabled', false));
    expect(vi.mocked(fetch).mock.calls[0][0]).toBe('https://pc.docketrun.in/dl/T?sum=1');
    await press('Share…', sheet());
    const [{ files }] = share.mock.calls[0];
    expect(files.map(({ name, type, size }) => [name, type, size])).toEqual([['report.pdf', 'application/pdf', 5000]]);
  });

  it('is only offered where the device takes these files, up to 100 MB', async () => {
    await openApp(['mercy', 'files']);
    await mark('film.mp4');                                                    // 1.5 GB
    expect(screen.queryByRole('button', { name: 'Share…' })).toBeNull();
    await press('Select nothing');
    await mark('photos');
    expect(screen.queryByRole('button', { name: 'Share…' })).toBeNull();
    await press('Select nothing');
    await mark('report.pdf');
    expect(screen.getByRole('button', { name: 'Share…' })).toBeTruthy();
    canShare.mockImplementationOnce(() => { throw new TypeError(); });
    await mark('notes.txt');
    expect(screen.queryByRole('button', { name: 'Share…' })).toBeNull();
  });
});

describe('downloads', () => {
  beforeEach(() => { vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {}); });

  it('of several are one zip, or one after the other: the next begins when the last byte of the one before has left the PC', async () => {
    const { mercy, links } = await openApp(['mercy', 'files']);
    let n = 0;
    mercy.more['files.download'] = () => ({ url: `/dl/${n += 1}`, name: `x${n}`, id: `row${n}` });
    await mark('report.pdf', 'notes.txt', 'photos');
    await press('Download');
    await press(/^One zip/, sheet());
    expect(mercy.of('files.download')).toEqual([{ items: ['/home/mercy/report.pdf', '/home/mercy/notes.txt', '/home/mercy/photos'] }]);
    await settle(() => new Promise((done) => { setTimeout(done, 250); }));
    await press('Download');
    await press(/^One after the other/, sheet());
    await waitFor(() => expect(mercy.of('files.download')).toHaveLength(2));
    const says = (id: string, state: 'running' | 'done' | 'waiting') => settle(async () => links.mercy.tell('transfers', { rows: [row({ id, dir: 'down', state })] }));
    await says('row2', 'running');
    expect(mercy.of('files.download')).toHaveLength(2);
    await says('row2', 'done');
    await waitFor(() => expect(mercy.of('files.download')).toHaveLength(3));
    await says('row3', 'waiting');                                             // its line broke: the browser goes on with it by itself
    await waitFor(() => expect(mercy.of('files.download').slice(1)).toEqual([{ items: ['/home/mercy/report.pdf'] }, { items: ['/home/mercy/notes.txt'] }, { items: ['/home/mercy/photos'] }]));
  });

  // In which order Chrome tells the listeners is seen in check.mjs only: the DOM of these tests does it in another one.
  it('are no leaving of the page: it asks only when he really closes it while files are on their way', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] });
    const { mercy } = twoPcs();
    mercy.more['files.download'] = () => ({ url: '/dl/1', name: 'x', id: 'd' });
    const leaves = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }));                    // true: the browser would ask
    const asked: boolean[] = [];
    vi.mocked(HTMLAnchorElement.prototype.click).mockImplementation(() => { asked.push(leaves()); });
    const release = holdPage();
    await fetchFiles([{ path: '/a' }], { pc: 'mercy', root: false, act: mercy.act });
    await vi.advanceTimersByTimeAsync(600);
    asked.push(leaves());
    release();
    expect(asked).toEqual([false, true]);
  });

  it('stop asking when the first one never began', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    const { mercy } = twoPcs();
    mercy.more['files.download'] = () => ({ url: '/dl/1', name: 'x', id: 'never' });
    const done = fetchEach([{ path: '/a' }, { path: '/b' }, { path: '/c' }], { pc: 'mercy', root: false, act: mercy.act });
    await vi.advanceTimersByTimeAsync(61_000);
    await done;
    expect(mercy.of('files.download')).toHaveLength(1);
  });
});

it('sends files to the chat after a question, and no folder', async () => {
  const { mercy, links } = await openApp(['mercy', 'files'], { before: ({ links: { mercy: link } }) => link.set({ caps: { ...link.get().caps, chat: true } }) });
  mercy.more['files.to_chat'] = () => ({ job: 'j' });
  await mark('report.pdf', 'notes.txt');
  await press('More');
  await press('Send to chat', sheet());
  // What goes into the chat of one PC can be fetched through the other one, on which colleagues work too.
  expect(await askedText()).toBe('Send 2 files from mercy to your chat? Telegram keeps a copy. Everybody who can log in to girni can fetch it too.');
  await sayYes();
  await waitFor(() => expect(mercy.of('files.to_chat')).toEqual([{ items: ['/home/mercy/report.pdf', '/home/mercy/notes.txt'] }]));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  const offers = async () => { await press('More'); const found = sheet().queryByRole('button', { name: 'Send to chat' }) !== null; await press('Close', sheet()); return found; };
  expect(await offers()).toBe(true);
  await mark('photos');
  expect(await offers()).toBe(false);
  await mark('photos');
  await settle(async () => links.mercy.set({ caps: { ...links.mercy.get().caps, chat: false } }));
  expect(await offers()).toBe(false);
});

it('lets the chat save into a folder, after a question, and takes it back without one', async () => {
  forgetPlaces();
  let folders: string[] = [];
  const act = (id: string, args: any): unknown => {
    if (id === 'files.places') return { rows: [], chat: folders };
    if (id === 'chat.folder') { folders = args.on ? [args.path] : []; return { folders }; }
    return true;
  };
  const nothing = () => {};
  const { link } = renderArea(<FolderSheet at={{ path: '/home/mercy/RLIPL' }} root={false} look={{ sort: 'name', desc: false, hidden: false }} onLook={nothing} onAsk={nothing} onSizes={nothing} onAll={nothing} onEnter={nothing} onClose={nothing} />, { caps: { chat: true }, act });
  await waitFor(() => expect(link.ran.some(({ id }) => id === 'files.places')).toBe(true));
  const toggle = () => screen.getByRole('switch', { name: 'Allow the chat to save here' });
  await settle(async () => { fireEvent.click(toggle()); });
  expect(await askedText()).toBe('Let files from the chat be saved in RLIPL on mercy? A file that arrives there can be one that programs read on their own, such as CLAUDE.md or conftest.py.');
  await sayYes();
  await waitFor(() => expect(toggle().getAttribute('aria-checked')).toBe('true'));
  await settle(async () => { fireEvent.click(toggle()); });
  await waitFor(() => expect(toggle().getAttribute('aria-checked')).toBe('false'));
  expect(link.ran.filter(({ id }) => id === 'chat.folder').map(({ args }) => args)).toEqual([{ path: '/home/mercy/RLIPL', on: true }, { path: '/home/mercy/RLIPL', on: false }]);
});

it('says one file, not one files', async () => {
  await openApp(['mercy', 'files'], { before: ({ links: { mercy: link } }) => link.set({ caps: { ...link.get().caps, chat: true } }) });
  await mark('report.pdf');
  await press('More');
  await press('Send to chat', sheet());
  expect(await askedText()).toMatch(/^Send 1 file from mercy to your chat\?/);
});

it('speaks the words of Windows', async () => {
  forgetPlaces();
  const disk = diskOf({ 'C:\\Users\\x': [entry('report.pdf')] }, { 'files.places': { rows: [{ id: 'home', name: 'Home', path: 'C:\\Users\\x' }, { id: 'downloads', name: 'Downloads', path: 'C:\\Users\\x\\Downloads' }] } });
  renderApp(['mercy', 'files', 'transfers'], { areas: [area], act: disk.answer, system: 'windows', topics: { transfers: { rows: [row({ folder: 'C:\\Users\\x\\Downloads' })] } } });
  expect((await screen.findAllByText(/^to mercy ~\\Downloads/, undefined, { timeout: 5000 })).length).toBeGreaterThan(0);
  expect(document.querySelector('.screen')!.textContent).not.toMatch(/\broot\b|Terminal|Super/);
});

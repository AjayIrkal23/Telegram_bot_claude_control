import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { formatTime, VpcError } from '../../../core/index.ts';
import { holdToConfirm, renderArea, typePin, type RenderAreaOptions } from '../../../core/testing.tsx';
import { forgetPlaces } from '../hooks/usePlaces.ts';
import { ChatPage } from './ChatPage.tsx';

/** The PC, which alone knows what is allowed: another device, the clock or Lock everything change it under the page. */
let pc: { until: number | null; folders: string[]; fails?: string; hold?: Promise<void> };
const UNTIL = 1_766_460_000;
const act = async (id: string, args: any): Promise<unknown> => {
  if (pc.fails === id) throw new VpcError('failed', 'vpc-root does not answer.');
  if (id === 'chat.files') { const { until } = pc; await pc.hold; return { until }; }
  if (id === 'files.places') return { rows: [{ id: 'home', name: 'Home', path: '/home/mercy' }], chat: pc.folders };
  if (id === 'vpc.chat.files') { pc.until = UNTIL; return { until: pc.until }; }
  if (id === 'vpc.chat.close') { pc.until = null; return { until: null }; }
  if (id === 'chat.folder') { pc.folders = args.on ? [...pc.folders, args.path] : pc.folders.filter((one) => one !== args.path); return { folders: pc.folders }; }
  return true;
};
beforeEach(() => { pc = { until: null, folders: [] }; forgetPlaces(); });
afterEach(() => { vi.useRealTimers(); });
const open = async (more: RenderAreaOptions = {}) => {
  const view = renderArea(<ChatPage />, { caps: { chat: true }, act, ...more });
  await settle(async () => {});
  return view;
};
const press = async (name: string) => settle(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const status = () => screen.getAllByRole('status')[0].textContent;
const ends = () => screen.queryByRole('button', { name: 'End it now' }) !== null;
const YES = `The chat may take files of mercy until ${formatTime(UNTIL)}.`;

it('needs the held button and the PIN each time, for the minutes that he chose', async () => {
  const { link } = await open();
  expect(status()).toMatch(/^The chat takes no files of mercy\./);
  expect(ends()).toBe(false);
  fireEvent.click(screen.getByRole('tab', { name: '60 min' }));
  await press('Allow it for 60 minutes');
  expect(await screen.findByText(/^Let the chat list and take files of mercy for 60 min\?/)).toBeTruthy();
  expect(pc.until).toBeNull();
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(link.ran.find(({ id }) => id === 'vpc.chat.files')).toMatchObject({ args: { minutes: 60 }, signed: true }));
  await waitFor(() => expect(status()).toBe(YES));
});

it('shows a yes that was given before, and one tap ends it, without a question and without a PIN', async () => {
  pc.until = UNTIL;
  const first = await open();
  expect(status()).toBe(YES);
  first.unmount();
  const { link } = await open();                                                                  // he left the page and comes back
  expect(status()).toBe(YES);
  await press('End it now');
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(link.ran.filter(({ id }) => id === 'vpc.chat.close')).toEqual([{ id: 'vpc.chat.close', args: {}, signed: true }]);
  expect(status()).toMatch(/^The chat takes no files of mercy\./);
  expect(ends()).toBe(false);
});

it('follows what happens elsewhere, and what it asked before his tap does not bring the yes back', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  await open();
  pc.until = UNTIL;                                                                              // from his other phone
  await settle(async () => vi.advanceTimersByTime(10_000));
  expect(status()).toBe(YES);
  let answer!: () => void;
  pc.hold = new Promise((done) => { answer = done; });
  await settle(async () => vi.advanceTimersByTime(10_000));
  await press('End it now');
  await settle(async () => answer());                                                            // "until 09:45", from before
  expect(status()).toMatch(/^The chat takes no files of mercy\./);
  pc = { until: UNTIL, folders: [] };
  await settle(async () => vi.advanceTimersByTime(10_000));
  expect(status()).toBe(YES);
  pc.until = null;                                                                               // Lock everything, a restart, the time
  await settle(async () => vi.advanceTimersByTime(10_000));
  expect(status()).toMatch(/^The chat takes no files of mercy\./);
});

it('never takes "I do not know" for a no', async () => {
  pc = { until: UNTIL, folders: [], fails: 'chat.files' };
  const { unmount } = await open();
  expect(status()).toBe('mercy does not say whether the chat may take its files now.');
  pc.fails = 'vpc.chat.close';
  await press('End it now');
  expect(await screen.findByText('It did not end. vpc-root does not answer.')).toBeTruthy();
  expect(status()).not.toMatch(/takes no files/);
  unmount();
  const { link } = await open();
  await settle(async () => link.set({ state: 'offline' }));
  expect(screen.getByText('mercy does not answer.')).toBeTruthy();
  expect(screen.queryByText(YES)).toBeNull();
});

// `ready` in Telegram and after a login with the password, `locked` in any other browser
it.each(['ready', 'locked'] as const)('can be ended while the PC is locked: %s', async (state) => {
  pc.until = UNTIL;
  const { link } = await open({ unlocked: false });
  await settle(async () => link.set({ state }));
  expect(status()).toBe('mercy is locked. After the unlock it says whether the chat may take its files now.');
  expect(screen.queryByRole('button', { name: /^Allow it/ })).toBeNull();
  await press('End it now');
  expect(pc.until).toBeNull();
  expect(screen.queryByRole('dialog')).toBeNull();                                               // no sheet for the PIN
  expect(status()).toMatch(/^The chat takes no files of mercy\./);
});

it('shows the folders into which the chat may save, and takes one back', async () => {
  pc.folders = ['/home/mercy/RLIPL', '/home/mercy/CODE_FILES/Reports'];
  await open();
  expect(screen.getByText('~/CODE_FILES/Reports')).toBeTruthy();
  const toggle = () => screen.getByRole('switch', { name: 'The chat may save in RLIPL' });
  expect(toggle().getAttribute('aria-checked')).toBe('true');
  await settle(async () => { fireEvent.click(toggle()); });
  await waitFor(() => expect(toggle().getAttribute('aria-checked')).toBe('false'));
  expect(pc.folders).toEqual(['/home/mercy/CODE_FILES/Reports']);
});

it('is not there on a PC without a bot, which is not asked either', async () => {
  const { link } = await open({ caps: { chat: false } });
  expect(screen.getByText('mercy has no bot')).toBeTruthy();
  expect(screen.queryByRole('button', { name: /^Allow it/ })).toBeNull();
  expect(link.ran.map(({ id }) => id)).not.toContain('chat.files');
});

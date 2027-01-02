import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { enterTelegram, leaveTelegram } from '../../core/testing/fakeTelegram.ts';
import { finger } from './testing/fakes.ts';
import { button, last, open, pageState, says, tell, usePage } from './testing/page.tsx';

/** What he does with the buttons around the picture: keyboard, clipboard, fingers, and leaving the app. */
vi.mock('./picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();

test('the phone\'s keyboard: the field gets the focus inside the tap, the key row stands above it, and closing it lets go of everything', async () => {
  await open();
  fireEvent.click(await button('Keyboard'));
  const field = screen.getByLabelText('Keyboard of mercy') as HTMLTextAreaElement;
  expect(document.activeElement).toBe(field);
  const row = await screen.findByRole('toolbar', { name: 'Keys' });
  fireEvent.click(within(row).getByRole('button', { name: 'Ctrl' }));
  expect(within(row).getByRole('button', { name: 'Ctrl' }).getAttribute('aria-pressed')).toBe('true');
  fireEvent.input(field, { target: { value: ' c' } });
  expect(last().sent.at(-1)).toEqual({ t: 'tap', code: 'KeyC', mods: ['ControlLeft'] });
  fireEvent.click(within(row).getByRole('button', { name: 'More keys' }));
  fireEvent.click(await button('Alt+Tab'));
  expect(last().sent.at(-1)).toEqual({ t: 'tap', code: 'Tab', mods: ['AltLeft'] });
  const press = new MouseEvent('pointerdown', { bubbles: true, cancelable: true });
  within(row).getByRole('button', { name: 'Esc' }).dispatchEvent(press);
  expect(press.defaultPrevented).toBe(true);
  fireEvent.click(await button('Close the keyboard'));
  expect(last().sent.at(-1)).toEqual({ t: 'release' });
  expect(screen.queryByRole('toolbar', { name: 'Keys' })).toBeNull();
});

test('with the keyboard open the header is covered: the strip of the keys says into which PC he types', async () => {
  await open();
  fireEvent.click(await button('Keyboard'));
  const strip = (await screen.findByRole('toolbar', { name: 'Keys' })).parentElement!;
  expect(fireEvent.mouseDown(within(strip).getByText('mercy'))).toBe(false);   // and a tap on it keeps the keyboard open
});

test('the name of the Super key is that of the PC\'s system', async () => {
  await open({ system: 'windows' });
  fireEvent.click(await button('Keyboard'));
  expect(within(await screen.findByRole('toolbar', { name: 'Keys' })).getByRole('button', { name: 'Windows' })).toBeTruthy();
  expect(screen.queryByText('Super')).toBeNull();
});

test('clipboard in both directions; several lines from the keyboard are shown first', async () => {
  const written = vi.fn(async () => {});
  Object.defineProperty(navigator, 'clipboard', { value: { writeText: written }, configurable: true });
  await open();
  fireEvent.click(await button('Clipboard'));
  fireEvent.change(await screen.findByLabelText(/Paste the text/), { target: { value: 'a\r\nb\u0007' } });
  fireEvent.click(await button('Paste to mercy'));
  expect(last().sent.at(-1)).toEqual({ t: 'paste', s: 'a\nb' });
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  fireEvent.click(await button('Clipboard'));
  fireEvent.click(await button('Copy from mercy'));
  expect(last().sent.at(-1)).toEqual({ t: 'copy' });
  await tell({ t: 'clip', text: 'from there' });
  fireEvent.click(await button('Copy'));
  expect(written).toHaveBeenCalledWith('from there');
  fireEvent.click(await button('Close'));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());

  fireEvent.input(screen.getByLabelText('Keyboard of mercy'), { target: { value: ' one\ntwo\nthree' } });
  await says('Paste 3 lines?');
  expect(last().input.filter(({ t }) => t === 'paste')).toHaveLength(1);
  fireEvent.click(await button('Paste to mercy'));
  expect(last().sent.at(-1)).toEqual({ t: 'paste', s: 'one\ntwo\nthree' });
});

test('hidden by the phone or by Telegram: release and pause; back: resume', async () => {
  const handlers: Record<string, () => void> = {};
  enterTelegram();
  Object.assign(window.Telegram!.WebApp!, { onEvent: (name: string, run: () => void) => { handlers[name] = run; } });
  await open();
  await act(async () => handlers.deactivated());
  expect(last().input.slice(-2)).toEqual([{ t: 'release' }, { t: 'pause' }]);
  await act(async () => handlers.activated());
  expect(last().sent.at(-1)).toEqual({ t: 'resume' });
  Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true });
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')); });
  expect(last().sent.at(-1)).toEqual({ t: 'pause' });
  delete (document as { visibilityState?: string }).visibilityState;
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')); });
  leaveTelegram();
});

test('a new connection to the PC opens the picture anew, because the old stream ended with the old one', async () => {
  const { link } = await open();
  await act(async () => link.set({ state: 'offline' }));
  await act(async () => link.set({ state: 'ready' }));
  await waitFor(() => expect(pageState.sockets.filter(({ readyState }) => readyState === 1)).toHaveLength(1));
  expect(pageState.sockets.length).toBeGreaterThan(1);
});

test('Touch in place of the trackpad: no mouse area, and it is kept on this device', async () => {
  const { unmount } = await open();
  expect(screen.getByRole('separator', { name: 'Size of the mouse area' })).toBeTruthy();
  fireEvent.click(await button('More'));
  fireEvent.click(await screen.findByRole('button', { name: /^Fingers/ }));
  fireEvent.click(await screen.findByRole('tab', { name: 'Touch' }));
  expect(screen.queryByRole('separator')).toBeNull();
  unmount();
  await open();
  expect(screen.queryByRole('separator')).toBeNull();
});

test('the row of a phone: Drag holds the left button until it is tapped again, Keys sends the combinations', async () => {
  await open();
  const row = screen.getByRole('toolbar', { name: 'Controls' });
  expect(within(row).getAllByRole('button').map(({ textContent }) => textContent)).toEqual(['Keyboard', 'Clipboard', 'Drag', 'Keys', 'More']);
  const drag = within(row).getByRole('button', { name: 'Drag' });
  const buttons = () => last().input.flatMap((message) => (message.t === 'btn' ? [[message.b, message.down]] : []));
  fireEvent.click(drag);
  expect(buttons()).toEqual([[0, true]]);
  expect(drag.getAttribute('aria-pressed')).toBe('true');
  fireEvent.click(drag);
  expect(buttons()).toEqual([[0, true], [0, false]]);
  expect(drag.getAttribute('aria-pressed')).toBe('false');
  fireEvent.click(within(row).getByRole('button', { name: 'Keys' }));
  fireEvent.click(await button('Alt+Tab'));
  expect(last().sent.at(-1)).toEqual({ t: 'tap', code: 'Tab', mods: ['AltLeft'] });
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());     // he sees what it did
});

test('a finger on the mouse area clicks', async () => {
  await open();
  const area = screen.getByRole('group', { name: 'Mouse area' });
  vi.useFakeTimers();
  finger(area, 1, 100, 500).up();
  vi.advanceTimersByTime(300);
  expect(last().input.slice(-3).map((message) => ('down' in message ? message.down : message.t))).toEqual(['mv', true, false]);
});

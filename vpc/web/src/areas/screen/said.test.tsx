import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { DESK } from './testing/fakes.ts';
import { button, last, open, pageState, says, tell, usePage } from './testing/page.tsx';

/** What he is told when something does not happen: a button never does nothing without a word. */
vi.mock('./picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
afterEach(() => { vi.useRealTimers(); });

test('a PC that does not answer Copy is said to; the next try says it anew', async () => {
  await open();
  fireEvent.click(await button('Clipboard'));
  vi.useFakeTimers({ shouldAdvanceTime: true });
  fireEvent.click(await button('Copy from mercy'));
  expect(screen.queryByText('mercy did not answer.')).toBeNull();
  await act(async () => { await vi.advanceTimersByTimeAsync(4100); });
  await says('mercy did not answer.');
  fireEvent.click(await button('Copy from mercy'));
  expect(screen.queryByText('mercy did not answer.')).toBeNull();
  await act(async () => { await vi.advanceTimersByTimeAsync(4100); });
  await says('mercy did not answer.');
  fireEvent.click(await button('Close'));                                   // and not held against the next time
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  fireEvent.click(await button('Clipboard'));
  await button('Copy from mercy');
  expect(screen.queryByText('mercy did not answer.')).toBeNull();
});

test('[Try again] is seen to be heard: "Connecting…" stands there anew, and after 10 s without an answer it says so again', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  await open({}, false);
  await act(() => vi.advanceTimersByTimeAsync(10_100));
  fireEvent.click(await button('Try again'));
  expect(screen.queryByText('mercy has not answered.')).toBeNull();
  expect(screen.getByText('Connecting…')).toBeTruthy();
  await act(() => vi.advanceTimersByTimeAsync(10_100));
  expect(screen.getByText('mercy has not answered.')).toBeTruthy();
});

test('while the PC holds input, the clipboard says why its buttons are dim, and Drag is dim too', async () => {
  await open();
  await tell({ t: 'control', granted: false, reason: 'local_user' });
  const row = screen.getByRole('toolbar', { name: 'Controls' });
  expect((within(row).getByRole('button', { name: 'Drag' }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(await button('Clipboard'));
  await says('mercy takes no input now.');
  await tell({ t: 'control', granted: true, reason: null });
  await waitFor(() => expect(screen.queryByText('mercy takes no input now.')).toBeNull());
  expect((within(row).getByRole('button', { name: 'Drag', hidden: true }) as HTMLButtonElement).disabled).toBe(false);
});

test('while the PC takes no input, Ctrl of the key row is not shown as held: the PC would never have heard of it', async () => {
  await open();
  fireEvent.click(await button('Keyboard'));
  await tell({ t: 'control', granted: false, reason: 'view_only' });
  const ctrl = within(await screen.findByRole('toolbar', { name: 'Keys' })).getByRole('button', { name: 'Ctrl' });
  fireEvent.click(ctrl);
  fireEvent.click(ctrl);
  expect(ctrl.getAttribute('aria-pressed')).toBe('false');
  await tell({ t: 'control', granted: true, reason: null });
  fireEvent.input(screen.getByLabelText('Keyboard of mercy'), { target: { value: ' c' } });
  expect(last().sent.at(-1)).toEqual({ t: 'text', s: 'c' });
});

test('while the PC takes no input, [Left], [Right] and [Keyboard] are dim too, and the sheet with the keys says why its buttons are', async () => {
  await open();
  const names = ['Left mouse button', 'Right mouse button', 'Keyboard'];
  const dim = () => names.map((name) => (screen.getByRole('button', { name }) as HTMLButtonElement).disabled);
  expect(dim()).toEqual([false, false, false]);
  await tell({ t: 'control', granted: false, reason: 'view_only' });
  expect(dim()).toEqual([true, true, true]);
  fireEvent.click(await button('Keys'));
  expect(((await button('Alt+Tab')) as HTMLButtonElement).disabled).toBe(true);
  await says('mercy takes no input now.');
});

test('what was copied from the PC is not shown while the app is locked', async () => {
  let locked = false;
  await open({ act: (id) => { if (id !== 'screen.open') return undefined; if (locked) throw new VpcError('locked', ''); return { ticket: 'T' }; } });
  fireEvent.click(await button('Clipboard'));
  fireEvent.click(await button('Copy from mercy'));
  await tell({ t: 'clip', text: 'secret of the PC' });
  await screen.findByDisplayValue('secret of the PC');
  locked = true;
  await act(async () => last().close());
  await waitFor(() => expect(screen.getByText('mercy is locked.')).toBeTruthy());
  expect(screen.queryByDisplayValue('secret of the PC')).toBeNull();
});

test('a text that is too long for the clipboard stays in the sheet', async () => {
  await open();
  fireEvent.click(await button('Clipboard'));
  fireEvent.change(await screen.findByLabelText(/Paste the text/), { target: { value: 'x'.repeat(200_001) } });
  fireEvent.click(await button('Paste to mercy'));
  await says(/This text is too long/);
  await act(() => new Promise((done) => { setTimeout(done, 400); }));           // a sheet that closes is still there for a moment
  expect(last().input.filter(({ t }) => t === 'paste')).toEqual([]);
  expect(screen.getByRole('dialog')).toBeTruthy();
  expect((screen.getByLabelText(/Paste the text/) as HTMLTextAreaElement).value).toHaveLength(200_001);
});

test('several lines cut down to one by him are asked for as one line', async () => {
  await open();
  fireEvent.click(await button('Keyboard'));
  fireEvent.input(screen.getByLabelText('Keyboard of mercy'), { target: { value: ' one\ntwo' } });
  await says('Paste 2 lines?');
  fireEvent.change(screen.getByLabelText(/This goes to mercy/), { target: { value: 'one' } });
  await says('Paste 1 line?');
});

test('"Only look" closes the sheet, so that he sees what it did', async () => {
  await open({ pc: 'girni' });                                            // a PC that others use too
  fireEvent.click(await button('More'));
  fireEvent.click(await screen.findByRole('switch', { name: 'Only look' }));
  expect(last().sent.at(-1)).toEqual({ t: 'give_control' });
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
});

/** The desktop that is shown is the session whose idle time the PC knows; a colleague's may stay locked for days. */
test('unlocked at the PC while another account stays locked: the picture comes by itself', async () => {
  const sessions = (locked: boolean) => ({ rows: [{ locked, idle_s: 3 }, { locked: true, idle_s: null }] });
  const { link } = await open({ topics: { monitors: { rows: DESK }, sessions: sessions(true) } });
  await tell({ t: 'closed', reason: 'locked' });
  await says('mercy\'s desktop is locked.');
  await act(async () => link.tell('sessions', sessions(false)));
  await waitFor(() => expect(pageState.sockets).toHaveLength(2));
});

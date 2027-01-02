import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { enterTelegram, leaveTelegram } from '../testing/fakeTelegram.ts';
import { holdToConfirm, renderArea, typePin } from '../testing.tsx';
import { runAct } from './runAct.tsx';
import { requestUnlock } from './unlock.tsx';

const dialog = () => document.querySelector<HTMLDialogElement>('dialog[open]:not([data-closing])');
const settle = (ms = 0) => act(() => new Promise((done) => { setTimeout(done, ms); }));

/** "Restart mercy?" held, and its PIN sent: the PC answers when `answer` is called. */
async function restarting() {
  let answer!: (value: unknown) => void;
  const waits = new Promise((done, fail) => { answer = (value) => (value instanceof Error ? fail(value) : done(value)); });
  const { link } = renderArea(<div />, { act: (id) => (id === 'power.reboot' ? waits : { running: [], users: [] }) });
  const end = vi.fn();
  act(() => { runAct(link, 'power.reboot', { delay_min: 0 }).then((data) => end('done', data), (error) => end(error.code)); });
  await holdToConfirm();
  await screen.findByText('The PIN of mercy, for this one step');
  return { link, end, answer };
}
const close = () => act(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'Close' }).at(-1)!); });

test('a sheet that is closed while the PC runs what was proved does not say that nothing happened', async () => {
  const { end, answer } = await restarting();
  await typePin();
  await close();
  await settle(250);
  expect(dialog()).toBeNull();
  expect(end).not.toHaveBeenCalled();                    // it cannot be taken back any more, so its end is what counts
  await act(async () => { answer(true); });
  expect(end).toHaveBeenCalledWith('done', true);
});

test('and when the PC then refuses it, the reason is shown', async () => {
  const { end, answer } = await restarting();
  await typePin();
  await close();
  await act(async () => { answer(new VpcError('wrong_pin', 'Wrong PIN', { tries_left: 3 })); });
  expect(end).toHaveBeenCalledWith('wrong_pin');
  expect(screen.getByText('Wrong PIN')).toBeTruthy();
});

test('a page that shows the error itself still gets the unlock sheet, and no second saying of it beside it', async () => {
  const { link } = renderArea(<div />, { unlocked: false, act: () => { throw new VpcError('failed', 'Claude gave no sign-in page.'); } });
  const end = vi.fn();
  act(() => { runAct(link, 'power.profile', { name: 'balanced' }, { ownError: true }).catch((error) => end(error.code)); });
  expect(await screen.findByText('The PIN of mercy')).toBeTruthy();
  await typePin();
  await waitFor(() => expect(end).toHaveBeenCalledWith('failed'));
  expect(screen.queryByText('Claude gave no sign-in page.')).toBeNull();
});

test('a PIN that was typed before he closed the sheet is not sent by an Enter that comes after', async () => {
  const { link, end } = await restarting();
  for (const digit of '246813') fireEvent.keyDown(window, { key: digit });
  await close();
  fireEvent.keyDown(window, { key: 'Enter' });
  await settle(20);
  expect(end).toHaveBeenCalledWith('cancelled');
  expect(link.ran.map(({ id }) => id)).not.toContain('power.reboot');
});

test('the unlock sheet goes when another window of this device unlocks the PC', async () => {
  const { link } = renderArea(<div />, { unlocked: false });
  const end = vi.fn();
  act(() => { void requestUnlock(link).then(end); });
  expect(dialog()?.textContent).toContain('Unlock mercy');
  act(() => link.set({ unlocked: true }));
  await waitFor(() => expect(end).toHaveBeenCalledWith(true));
  await waitFor(() => expect(dialog()).toBeNull());
});

test('a PC that takes this device off its list ends the wait for the unlock', async () => {
  const { link } = renderArea(<div />, { unlocked: false });
  const end = vi.fn();
  act(() => { void requestUnlock(link).then(end); });
  act(() => link.set({ state: 'offline' }));
  await settle(20);
  expect(end).not.toHaveBeenCalled();                    // a short gap: the sheet comes back with the connection
  act(() => link.set({ state: 'unpaired' }));
  await waitFor(() => expect(end).toHaveBeenCalledWith(false));
});

test('what waited for the unlock of a PC that stays away is given up, and does not begin by itself when the PC is back', async () => {
  vi.useFakeTimers();
  const { link } = renderArea(<div />, { unlocked: false });
  const end = vi.fn();
  act(() => { void requestUnlock(link).then(end); });
  act(() => link.set({ state: 'offline' }));
  await act(async () => { vi.advanceTimersByTime(20_000); });
  expect(end).not.toHaveBeenCalled();
  act(() => link.set({ state: 'connecting' }));
  await act(async () => { vi.advanceTimersByTime(15_000); });
  expect(end).toHaveBeenCalledWith(false);
  expect(screen.getByText('mercy is not connected.')).toBeTruthy();
});

test.each([['girni', 1], ['mercy', 0]])('a new PIN of %s: only on a PC that others use it says to take one of its own', async (pc, says) => {
  const { link } = renderArea(<div />, { pc, unlocked: false });
  act(() => { link.set({ pinSet: false }); void requestUnlock(link); });
  expect(dialog()?.textContent).toContain(`${pc} has no PIN yet. Set one now.`);
  expect(screen.queryAllByText('Others use this PC with your login and could read this PIN. Take one that you use on no other PC.')).toHaveLength(says);
});

test('a first PIN that the PC refuses: the sheet goes, and it says that none was set and why', async () => {
  const { link } = renderArea(<div />, { unlocked: false });
  act(() => link.set({ pinSet: false }));
  link.setPin = async () => { throw new VpcError('refused', 'This browser is only signed in for today. Use your phone for that.'); };
  act(() => { void requestUnlock(link); });
  await typePin();
  await typePin();
  await settle(250);
  expect(dialog()).toBeNull();
  expect(screen.getByText('No PIN was set on mercy. This browser is only signed in for today. Use your phone for that.')).toBeTruthy();
});

test.each([
  ['busy', 'Something else was running.', 'mercy is busy, so no PIN was set. Tap Set PIN to try again.'],
  ['need_phone', 'Not confirmed on the phone yet.', 'No PIN was set on mercy. Confirm this browser on your phone, then tap Set PIN.'],
] as const)('a first PIN that the PC answers "%s" to: it says that none was set, and "Set PIN" sends the same one again', async (code, msg, says) => {
  const { link } = renderArea(<div />, { unlocked: false });
  act(() => link.set({ pinSet: false }));
  const sent: string[] = [];
  Object.assign(link, { setPin: async (pin: Uint8Array) => {          // the fake's own takes nothing
    sent.push(new TextDecoder().decode(pin));
    pin.fill(0);                                          // as the seal does
    if (sent.length === 1) throw new VpcError(code, msg);
    link.set({ unlocked: true, pinSet: true });
    return { unlocked_until: 1 };
  } });
  act(() => { void requestUnlock(link); });
  await typePin();
  await typePin();
  expect(screen.getByRole('alert').textContent).toBe(says);
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Set PIN' })); });
  expect(sent).toEqual(['246813', '246813']);
});

test('the PIN that waits for another try does not outlast a hidden app', async () => {
  const { link } = renderArea(<div />, { unlocked: false });
  act(() => link.set({ pinSet: false }));
  link.setPin = async () => { throw new VpcError('busy', ''); };
  act(() => { void requestUnlock(link); });
  await typePin();
  await typePin();
  expect(screen.queryByRole('button', { name: '1' })).toBeNull();
  const seen = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
  act(() => { document.dispatchEvent(new Event('visibilitychange')); });
  seen.mockReturnValue('visible');
  act(() => { document.dispatchEvent(new Event('visibilitychange')); });
  expect(screen.getByRole('button', { name: '1' })).toBeTruthy();          // typed anew
  seen.mockRestore();
});

test('after the first PIN of a PC nothing asks for it again', async () => {
  enterTelegram();
  try {
    const { link } = renderArea(<div />, { unlocked: false });
    act(() => link.set({ pinSet: false }));
    link.setPin = async () => { link.set({ unlocked: true, pinSet: true }); await new Promise((done) => { setTimeout(done, 30); }); return { unlocked_until: 1 }; };
    act(() => { void requestUnlock(link); });
    await typePin();
    const titles = new Set<string>();
    const watch = new MutationObserver(() => titles.add(dialog()?.querySelector('h2')?.textContent ?? ''));
    watch.observe(document.body, { subtree: true, childList: true, characterData: true });
    await typePin();
    await settle(300);
    watch.disconnect();
    expect([...titles]).not.toContain('Unlock mercy');
    expect(link.get().unlocked).toBe(true);
  } finally {
    leaveTelegram();
  }
});

test('the finger is asked for what it confirms, and confirms nothing after he closed the sheet', async () => {
  const fake = enterTelegram();
  try {
    fake.bio.token = JSON.stringify({ mercy: 'token' });
    let finger!: () => void;
    const asked: string[] = [];
    const { link } = renderArea(<div />, { act: () => ({ running: [], users: [] }) });
    act(() => link.set({ methods: ['pin', 'bio'] }));
    window.Telegram!.WebApp!.BiometricManager.authenticate = ({ reason }, answer) => { asked.push(reason!); finger = () => answer(true, fake.bio.token); };
    act(() => { runAct(link, 'power.reboot', { delay_min: 0 }).catch(() => {}); });
    await holdToConfirm();
    await waitFor(() => expect(asked).toEqual(['Restart mercy?']));
    await close();
    await act(async () => { finger(); });
    await settle(20);
    expect(link.ran.map(({ id }) => id)).not.toContain('power.reboot');
  } finally {
    leaveTelegram();
  }
});

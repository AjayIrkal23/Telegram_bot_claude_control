import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { currentPath, go, replace } from '../state/nav.ts';
import { holdToConfirm, renderApp, typePin } from '../testing.tsx';
import type { NumberAsk } from '../types/wire.ts';

const CODE = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const APPROVE = ['mercy', 'settings', 'paired', 'approve'];
const click = (name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const settle = () => act(async () => { await Promise.resolve(); });
const sheets = () => document.querySelectorAll('dialog[open]').length;

afterEach(() => { replace([]); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

async function unpaired() {
  const view = renderApp();
  await act(async () => { view.links.mercy.set({ state: 'unpaired', ready: null }); view.links.girni.set({ state: 'unpaired', ready: null }); });
  return view;
}

test('the code is sent once, however often he presses Enter or the button: a PC takes three wrong ones only', async () => {
  const { link } = await unpaired();
  let fail = (_: Error) => {};
  const pair = vi.fn(() => new Promise<void>((_, no) => { fail = no; }));
  link.pair = pair;
  const field = screen.getByRole('textbox', { name: 'Pairing code' });
  fireEvent.change(field, { target: { value: CODE } });
  fireEvent.keyDown(field, { key: 'Enter' });
  fireEvent.keyDown(field, { key: 'Enter' });
  await settle();
  expect(screen.getByRole('button', { name: 'Connect' }).getAttribute('aria-busy')).toBe('true');
  await click('Connect');
  expect(pair).toHaveBeenCalledTimes(1);
  await act(async () => fail(new VpcError('failed', 'wrong code, 2 tries left')));
  expect(screen.getByRole('alert').textContent).toBe('Wrong code, 2 tries left');
  await click('Connect');
  expect(pair).toHaveBeenCalledTimes(2);
});

test('a computer that was to be connected only for today is asked for as that again, not as his own', async () => {
  const { link } = await unpaired();
  const asked = vi.fn(async ({ own }: { own: boolean }) => {
    link.set({ number: { number: '1234 5678', until: Date.now() + 60_000, own, state: 'waiting' } satisfies NumberAsk });
  });
  link.askByNumber = asked;
  await click('No code at hand? Connect by number');
  await act(async () => { fireEvent.click(screen.getByRole('radio', { name: /^Only for today/ })); });
  await click('Connect this browser');
  await act(async () => { link.set({ number: { ...link.get().number!, state: 'expired' } }); });
  expect(screen.getByText('Nobody answered in time.')).toBeTruthy();
  expect(screen.getByRole('radio', { name: /^Only for today/ }).getAttribute('aria-checked')).toBe('true');
  await click('Connect this browser');
  expect(asked.mock.calls.map(([{ own }]) => own)).toEqual([false, false]);
});

test('when too many ask, the page takes the 8 digits from his phone and sends them with the next try', async () => {
  const { link } = await unpaired();
  const asked = vi.fn(async (who: { window?: string }) => {
    if (!who.window) throw new VpcError('busy', 'Too many browsers have asked.');
  });
  link.askByNumber = asked;
  await click('No code at hand? Connect by number');
  expect(screen.queryByLabelText('Code from your phone')).toBeNull();
  await click('Connect this browser');
  expect(screen.getByRole('alert').textContent).toMatch(/^Too many ask just now/);
  fireEvent.change(screen.getByLabelText('Code from your phone'), { target: { value: '4829 1307' } });
  await click('Connect this browser');
  expect(asked.mock.calls.map(([who]) => who.window)).toEqual([undefined, '48291307']);
});

test('Enter twice on the number asks for one proof, not for two', async () => {
  const { link } = renderApp(APPROVE);
  const field = screen.getByLabelText('The number that the browser shows');
  fireEvent.change(field, { target: { value: '54567992' } });
  fireEvent.submit(field.closest('form')!);
  fireEvent.submit(field.closest('form')!);
  await settle();
  expect(sheets()).toBe(1);
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(link.ran.filter(({ id }) => id === 'vpc.web.approve')).toHaveLength(1));
});

test('after a browser was let in Back does not lead to the empty number field again', async () => {
  renderApp(['mercy', 'settings', 'paired'], { topics: { devices: { rows: [], browser_door: true } } });
  await act(async () => { go(APPROVE); });
  const before = history.length;
  const back = vi.spyOn(history, 'back');
  fireEvent.change(screen.getByLabelText('The number that the browser shows'), { target: { value: '54567992' } });
  await click('Allow');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(back).toHaveBeenCalledTimes(1));
  expect(history.length).toBe(before);
});

test('opened from the chat, the number leads to the list of the devices', async () => {
  renderApp(APPROVE, { topics: { devices: { rows: [], browser_door: true } } });
  fireEvent.change(screen.getByLabelText('The number that the browser shows'), { target: { value: '54567992' } });
  await click('Allow');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(currentPath()).toEqual(['mercy', 'settings', 'paired']));
});

test('Paste with nothing to paste says so, and leaves what stands in the field', async () => {
  let copied = '';
  vi.stubGlobal('navigator', Object.create(navigator, { clipboard: { value: { readText: async () => copied } } }));
  await unpaired();
  const field = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Pairing code' });
  fireEvent.change(field, { target: { value: 'ABCD' } });
  for (copied of ['', ' \n', '…']) {
    await click('Paste');
    expect(field.value).toBe('ABCD');
  }
  expect(screen.getAllByText('Paste the code into the field.').length).toBeGreaterThan(0);
  copied = 'efgh ijkl';
  await click('Paste');
  expect(field.value).toBe('EFGH IJKL');
});

test('out of a whole message the code is taken, and a text without one is not dropped without a word', async () => {
  await unpaired();
  const field = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Pairing code' });
  const typed = (value: string) => { fireEvent.change(field, { target: { value } }); return [field.value, screen.queryByRole('alert')?.textContent ?? '']; };
  const code = 'ABCD EFGH IJKL MNOP QRST UVWX YA';
  expect(typed(`The code of mercy: ${code}, good for 5 minutes.`)).toEqual([code, '']);
  expect(typed('Please look at the long message that I have sent you about it')).toEqual([code, 'There is no pairing code in that text.']);
  expect(typed(`${code}B`)).toEqual([code, '']);          // one key too many in a full field is no such text
});

test('where the browser has no clipboard, Copy says what to do', async () => {
  renderApp(['mercy', 'settings', 'paired'], {
    topics: { devices: { rows: [], browser_door: true } }, act: (id) => (id === 'vpc.pair.code' ? { code: CODE, expires: Date.now() / 1000 + 300 } : true),
  });
  vi.spyOn(console, 'error').mockImplementation(() => {});
  expect(navigator.clipboard).toBeUndefined();
  await click(/^Add a device/);
  await click('Show code');
  await holdToConfirm();
  await typePin();
  await click('Copy');
  expect(await screen.findByText('Copying is not allowed here. Select the code and copy it.')).toBeTruthy();
});

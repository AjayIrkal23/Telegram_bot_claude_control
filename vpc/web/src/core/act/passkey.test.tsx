import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, onTestFinished, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { openAnew } from '../pwa/opening.ts';
import type { FakeLink } from '../testing/fakeLink.ts';
import { enterTelegram, leaveTelegram } from '../testing/fakeTelegram.ts';
import { renderArea, typePin } from '../testing.tsx';
import type { Proof, Ready } from '../types/wire.ts';
import { offerPasskey, requestUnlock } from './unlock.tsx';

beforeEach(() => openAnew());

const PIN = '246813';
const DONE = 'Next time your passkey unlocks mercy.';
const bytes = new Uint8Array([1, 2, 3]).buffer;
const answer = { rawId: bytes, response: {
  clientDataJSON: bytes, authenticatorData: bytes, signature: bytes, getPublicKey: () => bytes, getPublicKeyAlgorithm: () => -7, getAuthenticatorData: () => bytes,
} };
const MADE = { cred_id: 'AQID', spki: 'AQID', alg: -7, client_data: 'AQID', auth_data: 'AQID' };

/** The passkeys of this browser, and a PC in it that takes one only from the PIN that it has just checked. */
function browser(link: FakeLink, create: () => Promise<unknown> = async () => answer) {
  const credentials = { create: vi.fn(create), get: async () => answer };
  Object.defineProperty(navigator, 'credentials', { value: credentials, configurable: true });
  vi.stubGlobal('PublicKeyCredential', function PublicKeyCredential() {});
  onTestFinished(() => { delete (navigator as { credentials?: unknown }).credentials; vi.unstubAllGlobals(); });
  const options = { challenge: 'AQID', rp_id: 'mercy.example', user_id: 'AQID', user_name: 'mercy', exclude: ['AQID'], allow: ['AQID'] };
  const again = { enrol: vi.fn(async () => ''), addPasskey: vi.fn(async (_made: Record<string, unknown>) => {}), fresh: vi.fn(() => true) };
  const typed: string[] = [];
  const unlock = vi.fn(async (proof: Proof, once?: boolean) => {
    const pin = proof.pin && new TextDecoder().decode(proof.pin);
    if (pin) typed.push(pin);
    if (pin && pin !== PIN) throw new VpcError('wrong_pin', 'Wrong PIN', { tries_left: 4 });
    link.set({ unlocked: true });
    return { unlocked_until: 1, ...(once ? { again } : {}) };
  });
  const { ready } = link.get();
  act(() => link.set({ ready: { ...ready!, device: { ...ready!.device, door: 'web', phone: false } } as Ready }));
  Object.assign(link, { passkeyOptions: async () => options, unlock });
  return { create: credentials.create, again, unlock, typed };
}
const make = () => act(async () => { fireEvent.click(await screen.findByRole('button', { name: 'Make a passkey' })); });
const sheet = () => document.querySelector('dialog[open]:not([data-closing])');

test('a passkey from "This app" or after a connection by number asks for the PIN, and is made only when it was right', async () => {
  const { link } = renderArea(<div />);
  const { create, again, typed } = browser(link);
  const over = vi.fn();
  act(() => { void offerPasskey(link).then(over); });
  await make();
  expect(screen.getByText('The PIN of mercy, once')).toBeTruthy();
  await typePin('999111');
  expect(await screen.findByText('Wrong PIN. 4 tries left.')).toBeTruthy();
  expect([create.mock.calls.length, over.mock.calls.length]).toEqual([0, 0]);
  await typePin();
  await screen.findByText(DONE);
  expect(typed).toEqual(['999111', PIN]);
  expect(again.addPasskey.mock.calls).toEqual([[MADE]]);
  await waitFor(() => expect(over).toHaveBeenCalled());
  expect(sheet()).toBeNull();
});

test('after an unlock by PIN the offered passkey takes that PIN along: nobody types it twice', async () => {
  const { link } = renderArea(<div />, { unlocked: false });
  const { again, typed } = browser(link);
  const over = vi.fn();
  act(() => { void requestUnlock(link).then(over); });
  await typePin();
  await make();
  await screen.findByText(DONE);
  expect([typed, again.addPasskey.mock.calls]).toEqual([[PIN], [[MADE]]]);
  expect(over).toHaveBeenCalledWith(true);
});

test('when the PC takes that PIN no more, as after a new connection, it is asked for before a passkey is made', async () => {
  const { link } = renderArea(<div />, { unlocked: false });
  const { create, again, typed } = browser(link);
  act(() => { void requestUnlock(link); });
  await typePin();
  await screen.findByRole('button', { name: 'Make a passkey' });
  again.fresh.mockReturnValue(false);
  await make();
  expect(create).not.toHaveBeenCalled();
  await typePin();
  await screen.findByText(DONE);
  expect([typed, again.addPasskey.mock.calls]).toEqual([[PIN, PIN], [[MADE]]]);
});

/** An unlock by PIN on a phone in Telegram, and its question for the finger. */
async function fingerOffered() {
  enterTelegram();
  onTestFinished(leaveTelegram);
  const { link } = renderArea(<div />, { unlocked: false });
  const made = browser(link);
  const over = vi.fn();
  act(() => { void requestUnlock(link).then(over); });
  await typePin();
  return { link, ...made, over, on: await screen.findByRole('button', { name: 'Switch on' }) };
}

test('the finger that is offered after an unlock takes that PIN along', async () => {
  const { again, typed, over, on } = await fingerOffered();
  await act(async () => { fireEvent.click(on); });
  await screen.findByText('Next time your fingerprint unlocks mercy.');
  expect([typed, again.enrol.mock.calls.length]).toEqual([[PIN], 1]);
  expect(over).toHaveBeenCalledWith(true);
});

test('when that PIN is too old, the finger too is switched on only after the PIN', async () => {
  const { again, typed, on } = await fingerOffered();
  again.fresh.mockReturnValue(false);
  await act(async () => { fireEvent.click(on); });
  expect(screen.getByText('The PIN of mercy, once')).toBeTruthy();
  expect(again.enrol).not.toHaveBeenCalled();
  await typePin();
  await screen.findByText('Next time your fingerprint unlocks mercy.');
  expect([typed, again.enrol.mock.calls.length]).toEqual([[PIN, PIN], 1]);
});

test('a lock takes the offer away, and what waited for the unlock does not go on', async () => {
  const { link, again, over } = await fingerOffered();
  act(() => link.set({ unlocked: false }));
  await waitFor(() => expect(over).toHaveBeenCalledWith(false));
  await waitFor(() => expect(sheet()).toBeNull());
  expect(again.enrol).not.toHaveBeenCalled();
});

test('a right PIN in a window that did not know of the passkey yet leads to the button for it', async () => {
  const { link } = renderArea(<div />, { unlocked: false });
  const { unlock } = browser(link);
  unlock.mockImplementationOnce(async () => {
    link.set({ methods: ['passkey'] });                      // as net/calls.ts takes them from the refusal
    throw new VpcError('refused', 'This browser unlocks with its passkey first.', { methods: ['passkey'] });
  });
  const over = vi.fn();
  act(() => { void requestUnlock(link).then(over); });
  await typePin();
  await screen.findByText('This browser unlocks with its passkey first.');
  expect(over).not.toHaveBeenCalled();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Use passkey' })); });
  await waitFor(() => expect(over).toHaveBeenCalledWith(true));
});

test('closing the question for the PIN makes no passkey', async () => {
  const { link } = renderArea(<div />);
  const { create, unlock } = browser(link);
  const over = vi.fn();
  act(() => { void offerPasskey(link).then(over); });
  await make();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Close' })); });
  expect(over).toHaveBeenCalled();
  expect([create.mock.calls, unlock.mock.calls]).toEqual([[], []]);
});

test.each([
  ['the browser', new DOMException('The operation either timed out or was not allowed.', 'NotAllowedError'), 'No passkey was made.'],
  ['the PC', new VpcError('refused', 'Too many passkeys.'), 'Too many passkeys.'],
])('a no of %s is said in words for him, and the question is over', async (_who, error, says) => {
  const { link } = renderArea(<div />);
  browser(link, () => Promise.reject(error));
  act(() => { void offerPasskey(link); });
  await make();
  await typePin();
  await screen.findByText(says);
  await waitFor(() => expect(sheet()).toBeNull());
});

/** The page seals something else while he shows his finger (the push address, after the unlock): the PC refuses the older seal. */
async function overtaken() {
  const { link } = renderArea(<div />);
  const made = browser(link);
  made.again.addPasskey.mockImplementationOnce(async () => {
    made.again.fresh.mockReturnValue(false);
    throw new VpcError('bad_args', 'This was sent before.');
  });
  const over = vi.fn();
  act(() => { void offerPasskey(link).then(over); });
  await make();
  await typePin();
  await waitFor(() => {                                     // the first question has played its way out, the second one stands
    expect([made.create.mock.calls.length, document.querySelectorAll('dialog').length]).toEqual([1, 1]);
    expect(sheet()).not.toBeNull();
  });
  expect(screen.getByText('The PIN of mercy, once')).toBeTruthy();
  return { ...made, over };
}

test('a passkey whose seal was overtaken asks for the PIN once more and sends the same answer of the browser', async () => {
  const { create, again, typed, over } = await overtaken();
  await typePin();
  await screen.findByText(DONE);
  expect([typed, create.mock.calls.length, again.addPasskey.mock.calls]).toEqual([[PIN, PIN], 1, [[MADE], [MADE]]]);
  await waitFor(() => expect(over).toHaveBeenCalled());
  expect(screen.queryByText('This was sent before.')).toBeNull();
  await waitFor(() => expect(sheet()).toBeNull());
});

test('closing that second question leaves the passkey unknown to the PC, and says so', async () => {
  const { again, over } = await overtaken();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Close' })); });
  await screen.findByText('No passkey was made.');
  await waitFor(() => expect(over).toHaveBeenCalled());
  expect(screen.queryByText(DONE)).toBeNull();
  expect(again.addPasskey).toHaveBeenCalledTimes(1);
});

test.each([
  ['the newest seal was refused', new VpcError('refused', 'Too many passkeys.'), true],
  ['the PC has a reason that a new PIN does not change, and the seal is old by now', new VpcError('refused', 'Too many passkeys.'), false],
  ['the PC cannot read what the browser answered', new VpcError('bad_args', 'client_data: not readable'), true],
  ['the connection ended, and the question for the browser went with it', new VpcError('offline', 'The connection to mercy ended.'), false],
])('when %s, that is said and the PIN is not asked again', async (_why, error, fresh) => {
  const { link } = renderArea(<div />);
  const { again, typed } = browser(link);
  again.addPasskey.mockImplementation(async () => { again.fresh.mockReturnValue(fresh); throw error; });
  act(() => { void offerPasskey(link); });
  await make();
  await typePin();
  await screen.findByText(error.msg);
  await waitFor(() => expect(sheet()).toBeNull());
  expect([typed, again.addPasskey.mock.calls.length]).toEqual([[PIN], 1]);
});

test('a passkey of this PC that the browser knows already is shown once, in place of "No passkey was made."', async () => {
  const { link } = renderArea(<div />);
  const { unlock, again } = browser(link, () => Promise.reject(new DOMException('already registered', 'InvalidStateError')));
  act(() => { void offerPasskey(link); });
  await make();
  await typePin();
  await screen.findByText(DONE);
  expect(unlock).toHaveBeenLastCalledWith({ passkey: { id: 'AQID', client_data: 'AQID', auth_data: 'AQID', signature: 'AQID' } });
  expect(again.addPasskey).not.toHaveBeenCalled();
});

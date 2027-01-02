import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { runAct } from '../act/runAct.tsx';
import { requestUnlock } from '../act/unlock.tsx';
import type { PcLink } from '../net/link.ts';
import { Overlays, Toasts } from '../shell/Overlays.tsx';
import { startApp } from '../state/app.ts';
import { holdPage } from '../state/hold.ts';
import { go, replace } from '../state/nav.ts';
import { holdToConfirm, renderApp, typePin } from '../testing.tsx';
import { fakeNet, paired, type FakeNet } from '../testing/fakeNet.ts';
import { enterTelegram, leaveTelegram, type FakeTelegram } from '../testing/fakeTelegram.ts';
import { fingerprintReady, saveFingerprint } from './biometric.ts';
import { bindTelegramButtons, useBackButton, useMainButton, useShownMain } from './buttons.ts';
import { deviceName, isPhone, platform } from './telegram.ts';

let telegram: FakeTelegram;
beforeEach(() => { telegram = enterTelegram(); });
afterEach(() => { leaveTelegram(); vi.unstubAllGlobals(); });

const tokens = () => JSON.parse(telegram.bio.token || '{}') as Record<string, string>;

/** Both PCs connected on the page of `page`, with the core's sheets drawn. */
async function both(page = 'mercy'): Promise<{ net: FakeNet; mercy: PcLink; girni: PcLink }> {
  const net = await fakeNet();
  const mercy = await paired(net, 'mercy', false);
  const girni = await paired(net, 'girni', false);
  await Promise.all([mercy.connect(), girni.connect()]);
  startApp({ pc: page, build: '1', bot: 'b', caa: true, pcs: [mercy.pc, girni.pc] }, [mercy, girni], []);
  render(<><Overlays /><Toasts /></>);
  return { net, mercy, girni };
}
async function unlockByPin(link: PcLink, offer: 'Switch on' | 'Not now' | null) {
  let done: Promise<boolean>;
  await act(async () => { done = requestUnlock(link); });
  await typePin();
  if (offer) {
    const button = await screen.findByRole('button', { name: offer });
    await act(async () => { fireEvent.click(button); });
  }
  expect(await done!).toBe(true);
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
}

test('one place holds the tokens of both PCs: switching girni on keeps mercy\'s, and each unlock changes only its own', async () => {
  const { mercy, girni } = await both();
  await unlockByPin(mercy, 'Switch on');
  const first = tokens();
  expect(Object.keys(first)).toEqual(['mercy']);
  await unlockByPin(girni, 'Switch on');
  const second = tokens();
  expect(second.mercy).toBe(first.mercy);
  expect(second.girni).toBeTruthy();

  await act(async () => { await mercy.root('auth.lock', {}); });
  await waitFor(() => expect(mercy.get().unlocked).toBe(false));
  await act(async () => { await requestUnlock(mercy); });         // the finger is asked at once, no key is pressed
  expect(mercy.get().unlocked).toBe(true);
  expect(tokens().girni).toBe(second.girni);
  expect(tokens().mercy).not.toBe(second.mercy);
});

test('an action that needs a proof uses the same token and brings no new one', async () => {
  const { net, mercy } = await both();
  await unlockByPin(mercy, 'Switch on');
  const before = telegram.bio.token;
  await act(async () => {
    const running = runAct(mercy, 'user.delete', { name: 'guest', remove_files: false });
    await holdToConfirm();
    await running;
  });
  expect(net.pcs.mercy.ran.at(-1)).toMatchObject({ act: 'user.delete', sealed: { bio: tokens().mercy } });
  expect(telegram.bio.token).toBe(before);
});

test('an old token is taken out, the keypad stays, and the next PIN renews it', async () => {
  const { net, mercy, girni } = await both();
  await unlockByPin(mercy, 'Switch on');
  await unlockByPin(girni, 'Switch on');
  const kept = tokens();
  net.pcs.mercy.devices.forEach((device) => { device.bio = 'another'; });
  await act(async () => { await mercy.root('auth.lock', {}); });
  await waitFor(() => expect(mercy.get().unlocked).toBe(false));
  let done: Promise<boolean>;
  await act(async () => { done = requestUnlock(mercy); });
  expect(await screen.findByText(/Type the PIN once/)).toBeTruthy();
  expect(tokens()).toEqual({ girni: kept.girni });
  await typePin();
  const offer = await screen.findByRole('button', { name: 'Switch on' });
  await act(async () => { fireEvent.click(offer); });
  expect(await done!).toBe(true);
  expect(Object.keys(tokens()).sort()).toEqual(['girni', 'mercy']);
});

test('two that ask for the fingerprint at the same moment both get an answer', async () => {
  await both();
  const manager = window.Telegram!.WebApp!.BiometricManager;
  let answer = () => {};
  Object.defineProperty(manager, 'isInited', { configurable: true, get: () => false });
  manager.init = vi.fn((done) => { answer = done!; return manager; });          // it may keep only the last one who asked
  const asked = Promise.all([fingerprintReady(), fingerprintReady()]);
  answer();
  expect(await asked).toEqual([true, true]);
  expect(manager.init).toHaveBeenCalledTimes(1);
});

test.each([[1, 'mercy'], [2, 'your PCs']])('asking for the fingerprint speaks of what it unlocks, with %i', async (many, words) => {
  telegram.bio.granted = false;
  const { mercy, girni } = await both();
  startApp({ pc: 'mercy', build: '1', bot: 'b', caa: true, pcs: [mercy.pc, girni.pc] }, [mercy, girni].slice(0, many), []);
  const ask = vi.spyOn(window.Telegram!.WebApp!.BiometricManager, 'requestAccess');
  await saveFingerprint('mercy', 'a token');
  expect(ask.mock.calls[0][0]).toEqual({ reason: `Unlock ${words} without typing the PIN` });
});

test('girni\'s own page never offers the fingerprint, so it never reads mercy\'s token', async () => {
  const net = await fakeNet();
  const girni = await paired(net, 'girni', false);
  await girni.connect();
  startApp({ pc: 'girni', build: '1', bot: 'b', caa: true, pcs: [net.pcs.mercy.pc, girni.pc] }, [girni], []);
  render(<Overlays />);
  telegram.bio.token = JSON.stringify({ mercy: 'secret of mercy' });
  await unlockByPin(girni, null);
  expect(tokens()).toEqual({ mercy: 'secret of mercy' });
});

test('Telegram\'s buttons get one handler for good, whatever is on view', () => {
  const pressed: string[] = [];
  function Page({ name }: { name: string }) {
    useMainButton({ text: name, onClick: () => pressed.push(name) });
    useBackButton(() => pressed.push(`back from ${name}`));
    return null;
  }
  bindTelegramButtons(() => pressed.push('back'));
  bindTelegramButtons(() => pressed.push('back'));
  const view = render(<Page name="one" />);
  view.rerender(<Page name="two" />);
  expect(telegram.handlers).toMatchObject({ main: [expect.any(Function)], back: [expect.any(Function)], second: [expect.any(Function)] });
  expect(telegram.main).toMatchObject({ text: 'two', is_visible: true });
  telegram.handlers.main.forEach((handler) => handler());
  expect(pressed).toEqual(['two']);
  view.unmount();
  expect(telegram.main.is_visible).toBe(false);
});

test('a finger that drags on the live screen, in a terminal or in the editor does not close the app', () => {
  renderApp(['mercy', 'files']);
  expect(telegram.swipes).toBe(true);
  for (const path of [['mercy', 'files', 'code'], ['mercy', 'terminal'], ['mercy', 'screen']]) {
    act(() => replace(path));
    expect(telegram.swipes).toBe(false);
    act(() => replace(['mercy', 'files']));
    expect(telegram.swipes).toBe(true);
  }
});

test('Back is there on every page but Home', () => {
  replace([]);
  expect(telegram.back).toBe(false);
  go(['mercy', 'files']);
  expect(telegram.back).toBe(true);
  replace([]);
  expect(telegram.back).toBe(false);
});

test('closing asks while anything holds the page, and not after the last one let go', () => {
  const [first, second] = [holdPage(), holdPage()];
  expect(telegram.closing).toBe(true);
  first();
  first();
  expect(telegram.closing).toBe(true);
  second();
  expect(telegram.closing).toBe(false);
});

test('a phone is a phone in every client, and a computer is none', () => {
  expect([platform, isPhone, deviceName()]).toEqual(['android', true, 'Ajay\'s phone']);
  leaveTelegram();
  expect([platform, isPhone]).toEqual(['browser', false]);
});

test('a browser draws the big button itself, from the same state', () => {
  leaveTelegram();
  let shown: string | undefined;
  function Bar() { shown = useShownMain()?.text; return null; }
  function Page() { useMainButton({ text: 'Keep', onClick() {} }); return null; }
  render(<><Page /><Bar /></>);
  expect(shown).toBe('Keep');
});

/** What a page calls the thing in his hand, and which PC it names. */
import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { replace } from '../state/nav.ts';
import { askedText, renderApp } from '../testing.tsx';
import { enterTelegram, leaveTelegram } from '../testing/fakeTelegram.ts';
import { readClient } from '../telegram/telegram.ts';
import { APP_NAME } from '../name.ts';
import { held, hisPhone } from './held.ts';

// The spy on the agent goes first: taken back after Telegram has left, it would bring Telegram's phone agent with it.
afterEach(() => { replace([]); vi.restoreAllMocks(); leaveTelegram(); });

const device = { id: 'a', label: 'Phone', door: 'tg', phone: true, origin: 'https://pc.docketrun.in', browser: null, last_used: null, this: true };

test('the word for what he holds: a phone, a computer in Telegram, a browser', () => {
  expect([held(), hisPhone()]).toEqual(['this browser', 'your phone']);
  enterTelegram();
  expect([held(), hisPhone()]).toEqual(['this phone', 'this phone']);
  Object.assign(window.Telegram!.WebApp!, { platform: 'tdesktop' });
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Mozilla/5.0 (X11; Linux x86_64) Chrome/159.0');
  readClient();
  expect([held(), hisPhone()]).toEqual(['this computer', 'your phone']);
});

test('on a computer the row of a PC that has no phone of his does not call the computer a phone', async () => {
  renderApp(['girni', 'settings', 'paired'], { topics: { devices: { rows: [device], browser_door: true } } });
  expect(screen.getByText('Connect your phone to girni\'s own page once')).toBeTruthy();
});

test('the question before turning off a PC of Windows names no Linux command', async () => {
  renderApp(['mercy', 'settings', 'app'], { system: 'windows' });
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: new RegExp(`^Turn off ${APP_NAME}`) })); });
  const asked = await askedText();
  expect(asked).toContain('Start it again at mercy itself.');
  expect(asked).not.toContain('sudo');
});

test('a PC that the login PC does not show: both are named, and the code still connects', async () => {
  const { links } = renderApp();
  await act(async () => { links.girni.set({ state: 'unpaired', ready: null, refusal: { code: 'not_shown', msg: 'mercy gives no pass for that PC.' } }); });
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Connect girni' })); });
  expect(screen.getByRole('alert').textContent).toBe('mercy gives no pass for girni. Connect with a code, or show girni under This app › Web login in Telegram.');
  expect(screen.getByLabelText('Pairing code')).toBeTruthy();
});

test.each([
  ['girni', 'Sign in to girni', 'Others use girni too'],
  ['mercy', 'Sign in', 'Name'],
] as const)('the sign-in page of %s names the PC only where its address does', async (page, heading, says) => {
  const { links } = renderApp([], { page, unlocked: false });
  if (page === 'girni') (await import('../state/app.ts')).getConfig().home = 'pc.docketrun.in';
  await act(async () => { Object.values(links).forEach((link) => link.set({ state: 'unpaired', loginOffered: true, refusal: null })); });
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(heading);
  expect(document.body.textContent).toContain(says);
});

test('the line about saving the password keeps its place when he ticks the box, so the form does not move', async () => {
  const { links } = renderApp([], { unlocked: false });
  await act(async () => { Object.values(links).forEach((link) => link.set({ state: 'unpaired', loginOffered: true, refusal: null })); });
  const line = screen.getByText('If this browser asks to save the password, say no.');
  fireEvent.click(screen.getByRole('checkbox'));
  expect(screen.getByText('If this browser asks to save the password, say no.')).toBe(line);
  expect(line.className).toContain('unsaid');
});

import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { button, last, open, pageState, usePage } from './testing/page.tsx';

/** A second tap of a double tap lands on the sheet that the first one opened. It must do nothing there. */
vi.mock('./picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
afterEach(() => { vi.useRealTimers(); });

const PLACE = { clientX: 300, clientY: 700 };
/** A finger: it comes down and goes up, and the browser makes the click of it. */
const tap = (on: Element, place = PLACE) => { fireEvent.pointerDown(on, place); fireEvent.pointerUp(on, place); fireEvent.click(on, { ...place, detail: 1 }); };
const row = () => screen.getByRole('toolbar', { name: 'Controls' });
const opener = (name: string) => within(row()).getByRole('button', { name });
const sent = () => last().sent.filter(({ t }) => t === 'tap');

test('a double tap on [Keys] sends nothing to the PC and leaves the sheet open', async () => {
  await open();
  vi.useFakeTimers({ shouldAdvanceTime: true });
  tap(opener('Keys'));
  const print = await button('Print screen');
  vi.advanceTimersByTime(180);
  tap(print);
  expect(sent()).toEqual([]);
  expect(screen.getByRole('dialog')).toBeTruthy();
  vi.advanceTimersByTime(400);                                            // and from then on it is an ordinary button
  tap(print);
  expect(sent()).toEqual([{ t: 'tap', code: 'PrintScreen' }]);
});

test('a second tap beside the sheet does not close it, and one on a switch leaves it as it was', async () => {
  await open();
  vi.useFakeTimers({ shouldAdvanceTime: true });
  tap(opener('More'));
  const sheet = await screen.findByRole('dialog');
  vi.advanceTimersByTime(150);
  tap(sheet);                                                             // beside the panel, says the browser
  const [toggle] = within(sheet).getAllByRole('switch');
  const before = toggle.getAttribute('aria-checked');
  tap(toggle);
  expect(toggle.getAttribute('aria-checked')).toBe(before);
  expect(screen.getByRole('dialog')).toBeTruthy();
  vi.advanceTimersByTime(400);
  tap(sheet);
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
});

test('a quick tap at another place of the sheet counts at once, and so does a key of the keyboard', async () => {
  await open();
  vi.useFakeTimers({ shouldAdvanceTime: true });
  tap(opener('Keys'));
  const alt = await button('Alt+Tab');
  vi.advanceTimersByTime(100);
  tap(alt, { clientX: 100, clientY: 400 });
  expect(sent()).toEqual([{ t: 'tap', code: 'Tab', mods: ['AltLeft'] }]);
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  tap(opener('Keys'));
  fireEvent.click(await button('Print screen'));                          // Enter or Space: a click without a place
  expect(sent().at(-1)).toEqual({ t: 'tap', code: 'PrintScreen' });
});

import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { button, last, open, pageState, says, usePage } from '../testing/page.tsx';

/** What the live picture costs: it stays low on mobile data, follows the network, and "More" says what it has used. */
vi.mock('../picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
const network = (connection: object) => Object.defineProperty(navigator, 'connection', { value: Object.assign(new EventTarget(), connection), configurable: true });
afterEach(() => { delete (navigator as { connection?: object }).connection; });
const asked = () => { const { t: _, ...rate } = last().sent.findLast(({ t }) => t === 'rate') as any; return rate; };

test('closer on mobile data: 1.5 Mbit/s, more as soon as he is on Wi-Fi, and back when he leaves', async () => {
  network({ type: 'cellular' });
  const { link } = await open();
  expect(link.ran.find(({ id }) => id === 'screen.open')!.args).toMatchObject({ maxw: 1280, kbit: 1500 });
  fireEvent.click(await button('Larger'));
  await waitFor(() => expect(asked()).toEqual({ maxw: 1920, fps: 15, kbit: 1500 }));
  const { connection } = navigator as unknown as { connection: EventTarget & { type: string } };
  const goes = (type: string) => act(async () => { connection.type = type; connection.dispatchEvent(new Event('change')); });
  await goes('wifi');
  await waitFor(() => expect(asked()).toEqual({ maxw: 1920, fps: 30, kbit: 3400 }));
  await goes('cellular');
  await waitFor(() => expect(asked()).toEqual({ maxw: 1920, fps: 15, kbit: 1500 }));
});

test('More says what it has used, the most that it takes, and why', async () => {
  network({ type: 'cellular' });
  await open();
  fireEvent.click(await button('More'));
  await says('Up to 1.5 Mbit/s on mobile data. “Sharp text” takes up to 4.');
  expect(screen.getByText('Data').closest('div')!.textContent).toContain('15 B');                 // the one picture so far
  await act(async () => { last().picture(2); });
  await waitFor(() => expect(screen.getByText('30 B')).toBeTruthy(), { timeout: 2000 });
  fireEvent.click(screen.getByRole('tab', { name: 'Sharp text' }));
  expect(screen.getByText('Up to 4 Mbit/s')).toBeTruthy();                     // at once, the number that the line above promised
  await waitFor(() => expect(asked().kbit).toBe(4000));
});

test('a phone that does not tell its network, as every iPhone, and one that saves data', async () => {
  const { unmount } = await open();
  fireEvent.click(await button('More'));
  await says('Up to 1.5 Mbit/s, because this phone does not say whether it is on Wi-Fi. “Sharp text” takes up to 4.');
  unmount();
  network({ type: 'wifi', saveData: true });
  await open();
  fireEvent.click(await button('More'));
  await says('Up to 1.5 Mbit/s while data saving is on. “Sharp text” takes up to 4.');
});

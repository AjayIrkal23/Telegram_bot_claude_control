import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import { formatTime } from '../lib/format.ts';
import { VpcError } from '../net/error.ts';
import { currentPath, replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';

const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const until = Math.round(Date.now() / 1000) + 3600;
const open = (answer: { asking: boolean; until: number | null }, browser_door = true) =>
  renderApp(['mercy', 'settings', 'paired'], { topics: { devices: { rows: [], browser_door } }, act: (id) => (id === 'vpc.web.door' ? answer : true) });

afterEach(() => replace([]));

test('connecting a browser opens the number field when a browser may ask', async () => {
  const { link } = open({ asking: true, until: null });
  await click(button(/^Connect a browser/));
  await waitFor(() => expect(currentPath()).toEqual(['mercy', 'settings', 'paired', 'approve']));
  expect(link.ran).toMatchObject([{ id: 'vpc.web.door', args: { open: true } }]);
});

test('after three wrong numbers it says until when no browser may ask, and shows no number field', async () => {
  open({ asking: false, until });
  await click(button(/^Connect a browser/));
  expect(await screen.findByText(`Three wrong numbers: no new browser may ask until ${formatTime(until)}.`)).toBeTruthy();
  expect(currentPath()).toEqual(['mercy', 'settings', 'paired']);
});

test('the switch of the door says the same, so that nobody waits for a browser that is refused', async () => {
  open({ asking: false, until }, false);
  await click(screen.getByRole('switch', { name: 'Browser door' }));
  expect(await screen.findByText(`Three wrong numbers: no new browser may ask until ${formatTime(until)}.`)).toBeTruthy();
});

test('a reading that fails once leaves the list there, and only a lock takes it away', async () => {
  const row = { id: 'd2', label: 'Chrome on Windows', door: 'web', phone: false, origin: '', browser: null, last_used: null, this: false };
  const { link } = renderApp(['mercy', 'settings', 'paired'], { topics: { devices: { rows: [row], browser_door: true } } });
  expect(screen.getByText('Chrome on Windows')).toBeTruthy();
  await act(async () => { link.tell('devices', new VpcError('timeout', 'mercy did not answer.')); });
  expect(screen.getByText('Chrome on Windows')).toBeTruthy();
  expect(screen.queryByText('mercy did not answer.')).toBeNull();
  await act(async () => { link.set({ unlocked: false }); });
  expect(screen.queryByText('Chrome on Windows')).toBeNull();
  expect(screen.getByText('mercy is locked.')).toBeTruthy();
});

test('while the PC does not answer its devices can be read, but nothing of them pressed', async () => {
  const row = { id: 'd2', label: 'Chrome on Windows', door: 'web', phone: false, origin: '', browser: null, last_used: null, this: false };
  const { link } = renderApp(['mercy', 'settings', 'paired'], { topics: { devices: { rows: [row], browser_door: true } } });
  const off = () => [button('More for Chrome on Windows'), button(/^Add a device/), screen.getByRole('switch', { name: 'Browser door' }), button('Remove all browsers')]
    .map((one) => one.matches(':disabled'));
  expect(off()).toEqual([false, false, false, false]);
  await act(async () => { link.set({ state: 'offline' }); });
  expect(off()).toEqual([true, true, true, true]);
  expect(button(/^Lock everything/).matches(':disabled')).toBe(false);
});

test('Lock everything calls the terminal as the system of the PC does', () => {
  renderApp(['mercy', 'settings', 'paired'], { system: 'windows', topics: { devices: { rows: [], browser_door: true } } });
  expect(screen.getByText('Ends every unlock, screen and PowerShell view. Needs no PIN.')).toBeTruthy();
});

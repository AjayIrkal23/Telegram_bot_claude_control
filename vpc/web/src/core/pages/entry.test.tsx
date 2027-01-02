import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import { currentPath, replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import type { AreaDef } from '../types/area.ts';

const click = (name: string) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const claude: AreaDef = { id: 'claude', tab: 'settings', group: 'system', title: 'Claude', icon: () => null, order: 80, Page: () => <p>projects</p> };

afterEach(() => replace([]));

test('the page before connecting says which app this is, and which PC', async () => {
  const { links } = renderApp();
  await act(async () => { links.mercy.set({ state: 'unpaired', ready: null }); links.girni.set({ state: 'unpaired', ready: null }); });
  const [name, heading] = [screen.getByText('Docketrun Assist'), screen.getByRole('heading', { level: 1 })];
  expect(heading.textContent).toBe('Connect this browser to mercy');
  expect(name.compareDocumentPosition(heading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test('a PC whose clock is wrong says that, because closing the app would not help', async () => {
  const { links } = renderApp(['mercy', 'overview']);
  const refuse = (msg: string) => act(async () => { links.mercy.set({ state: 'unpaired', ready: null, refusal: { code: 'bad_init_data', msg } }); });
  await refuse('The clock of this PC is behind. Set it right, then open the app again.');
  expect(screen.getByRole('alert').textContent).toBe('The clock of this PC is behind. Set it right, then open the app again.');
  expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Close the app' })).toBeNull();
  await refuse('The app has been open too long. Close it and open it again from the bot.');
  expect(screen.getByRole('button', { name: 'Close the app' })).toBeTruthy();
});

test('"⋯" beside the name of a PC leads to Claude there, first of all', async () => {
  renderApp([], { areas: [claude] });
  await click('More for girni');
  const rows = [...document.querySelectorAll('dialog[open] button')].map((button) => button.textContent).filter(Boolean);
  expect(rows).toEqual(['Claude', 'Lock girni', 'Restart girni', 'Switch girni off']);
  await click('Claude');
  expect(currentPath()).toEqual(['girni', 'settings', 'claude']);
  expect(screen.getByText('projects')).toBeTruthy();
});

test('what a PC does not have is said when the PC has said so, not while it has not answered yet', async () => {
  const { links } = renderApp([], { areas: [{ ...claude, needs: ['claude'] }] });
  const { ready } = links.mercy.get();
  await act(async () => { links.mercy.set({ state: 'connecting', ready: null, caps: {} }); replace(['mercy', 'settings', 'claude']); });
  expect(screen.queryByText(/has no bot/)).toBeNull();
  await act(async () => { links.mercy.set({ state: 'ready', ready }); });
  expect(screen.getByText('mercy has no bot, and Claude is started through it.')).toBeTruthy();
  await act(async () => { links.mercy.set({ caps: { claude: true } }); });
  expect(screen.getByText('projects')).toBeTruthy();
});

test('the overview of a PC that does not answer says that, and not that there is no such page', async () => {
  const { links } = renderApp(['girni', 'overview']);
  await act(async () => { links.girni.set({ state: 'offline', offlineSince: Date.now() }); });
  expect(screen.getByRole('heading', { name: 'girni does not answer' })).toBeTruthy();
  expect(screen.queryByText(/no such page/)).toBeNull();
});

test('a try by hand that changes nothing says so', async () => {
  const { links } = renderApp(['girni', 'overview']);
  await act(async () => { links.girni.set({ state: 'offline', offlineSince: Date.now() }); });
  await click('Try now');
  expect(screen.getByText('girni still does not answer.')).toBeTruthy();
  await act(async () => { links.girni.set({ state: 'unpaired', ready: null, refusal: { code: 'door_closed', msg: '' } }); });
  await click('Try again');
  expect(screen.getByText('girni still says no.')).toBeTruthy();
});

test('without that area there is no row that leads nowhere', async () => {
  renderApp([]);
  await click('More for girni');
  expect(screen.queryByRole('button', { name: 'Claude' })).toBeNull();
  expect(screen.getByRole('button', { name: 'Restart girni' })).toBeTruthy();
});

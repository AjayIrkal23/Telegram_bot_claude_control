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

test('"⋯" beside the name of a PC leads to Claude there, first of all', async () => {
  renderApp([], { areas: [claude] });
  await click('More for girni');
  const rows = [...document.querySelectorAll('dialog[open] button')].map((button) => button.textContent).filter(Boolean);
  expect(rows).toEqual(['Claude', 'Lock girni', 'Restart', 'Switch off']);
  await click('Claude');
  expect(currentPath()).toEqual(['girni', 'settings', 'claude']);
  expect(screen.getByText('projects')).toBeTruthy();
});

test('without that area there is no row that leads nowhere', async () => {
  renderApp([]);
  await click('More for girni');
  expect(screen.queryByRole('button', { name: 'Claude' })).toBeNull();
  expect(screen.getByRole('button', { name: 'Restart' })).toBeTruthy();
});

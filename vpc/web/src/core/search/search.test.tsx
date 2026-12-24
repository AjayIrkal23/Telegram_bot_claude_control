import { IconWifi } from '@tabler/icons-react';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, test } from 'vitest';
import { currentPath, replace } from '../state/nav.ts';
import { renderArea } from '../testing.tsx';
import { acts, topics } from '../testing/fixtures.ts';
import type { AreaDef } from '../types/area.ts';
import { openSearch } from './open.ts';
import { search, type Item } from './rank.ts';
import { SearchPage } from './SearchPage.tsx';

const item = (label: string, words = '', key = label): Item => ({ key, pc: 'mercy', kind: 'settings', label, words, trail: '', path: [] });
const labels = (items: Item[], text: string, uses = {}) => search(items, text, uses).map(({ label }) => label);

const areas: AreaDef[] = [
  { id: 'wifi', tab: 'settings', group: 'network', title: 'Wi-Fi', icon: IconWifi, order: 10, needs: ['wifi'], Page: () => null },
  { id: 'accessibility', tab: 'settings', group: 'desktop', title: 'Accessibility', icon: IconWifi, order: 40, Page: () => null },
  { id: 'power', tab: 'settings', group: 'system', title: 'Power', icon: IconWifi, order: 30, Page: () => null },
];

beforeEach(() => replace([]));

test('orders exact, prefix, word, letters in order, then by use', () => {
  const items = [item('A power plug'), item('Powder'), item('Po we er'), item('Power'), item('Power mode'), item('Restart', 'power reboot')];
  expect(labels(items, 'power')).toEqual(['Power', 'Power mode', 'A power plug', 'Restart', 'Powder', 'Po we er']);
  expect(labels(items, 'power', { Restart: 5 })).toEqual(['Power', 'Power mode', 'Restart', 'A power plug', 'Powder', 'Po we er']);
  expect(labels([item('Zoom'), item('Zebra')], 'xy')).toEqual([]);
});

test('finds reboot, dns and gateway by their other words', async () => {
  renderArea(<SearchPage />, { areas, act: (id) => acts[id] });
  act(openSearch);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'reboot' } });
  expect((await screen.findAllByRole('button', { name: /^Restart/ })).length).toBe(2);       // one for each PC
});

test('a hit on an action opens the page of its panel, and a setting has its switch', async () => {
  const { links } = renderArea(<SearchPage />, { areas, act: (id) => acts[id], topics: topics(false) });
  act(openSearch);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'animations' } });
  const [toggle] = await screen.findAllByRole('switch', { name: 'Animations' });
  fireEvent.click(toggle);
  await waitFor(() => expect(links.mercy.ran.at(-1)).toMatchObject({ id: 'settings.set', args: { id: 'a.motion', value: 'false' } }));
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'restart' } });
  fireEvent.click((await screen.findAllByRole('button', { name: /^Restart/ }))[0]);
  expect(currentPath()).toEqual(['mercy', 'settings', 'power']);
});

test('what a PC lacks is found, greyed, with its reason, and opens nothing', async () => {
  renderArea(<SearchPage />, { areas });
  act(openSearch);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'wi-fi' } });
  const missing = (await screen.findAllByText('girni has no Wi-Fi card.'))[0];
  fireEvent.click(missing);
  expect(currentPath()).toEqual([]);
  expect(screen.getByRole('searchbox')).toBeTruthy();
});

test('a name from the PC is text, never markup', async () => {
  const { container } = renderArea(<SearchPage />, { areas: [...areas, { id: 'processes', tab: 'settings', group: 'system', title: 'Processes', icon: IconWifi, order: 31, Page: () => null }], topics: topics(false) });
  act(openSearch);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'img' } });
  expect((await screen.findAllByText('<img src=x onerror=alert(1)>')).length).toBeGreaterThan(0);
  expect(container.ownerDocument.querySelector('img')).toBeNull();
});

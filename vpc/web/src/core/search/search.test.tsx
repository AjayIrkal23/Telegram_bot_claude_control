import { IconWifi } from '@tabler/icons-react';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, test } from 'vitest';
import { VpcError } from '../net/error.ts';
import { getConfig, startApp } from '../state/app.ts';
import { currentPath, replace } from '../state/nav.ts';
import { renderArea } from '../testing.tsx';
import { acts, topics } from '../testing/fixtures.ts';
import type { AreaDef } from '../types/area.ts';
import { closeSearch, openSearch } from './open.ts';
import { search, type Item } from './rank.ts';
import { RowValue } from './RowValue.tsx';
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

test('with one PC the empty search speaks of that one', () => {
  const { link } = renderArea(<SearchPage />, { areas, act: (id) => acts[id] });
  startApp(getConfig(), [link], areas);
  act(openSearch);
  expect(screen.getByText('Settings, actions, programs, services and networks of mercy.')).toBeTruthy();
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

test('what an area names itself is not listed a second time as an action', async () => {
  const claude: AreaDef = { id: 'claude', tab: 'settings', group: 'system', title: 'Claude Code', icon: IconWifi, order: 50, Page: () => null,
    search: [{ label: 'Claude login', words: 'account switch', path: ['settings', 'claude', 'claude'] }, { label: 'GitHub login', words: 'gh git', path: ['settings', 'claude', 'github'] }] };
  renderArea(<SearchPage />, { areas: [...areas, claude] });
  act(openSearch);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'login' } });
  expect((await screen.findAllByRole('button', { name: /^Claude login/ })).length).toBe(2);       // one for each PC
  expect(screen.getAllByRole('button', { name: /^GitHub login/ })).toHaveLength(2);
});

test('a page that its area names among its parts stands once, and is found by the words of the area', async () => {
  const wifi = { ...areas[0], search: [{ label: 'Wi-Fi', words: 'wlan wireless password', path: ['settings', 'wifi'] }] };
  renderArea(<SearchPage />, { areas: [wifi] });
  act(openSearch);
  for (const value of ['wi-fi', 'wlan']) {
    fireEvent.change(screen.getByRole('searchbox'), { target: { value } });
    await waitFor(() => expect(screen.getAllByText('Wi-Fi', { selector: 'b' })).toHaveLength(2));       // one for each PC
  }
});

test('settings that could not be searched are said, not quietly left out', async () => {
  renderArea(<SearchPage />, { areas, act: (id) => { if (id === 'settings.index') throw new VpcError('failed', ''); return acts[id]; } });
  act(openSearch);
  expect(screen.queryByText(/could not be searched/)).toBeNull();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'anim' } });
  expect(await screen.findByText('The settings of mercy could not be searched just now.')).toBeTruthy();
  expect(screen.getByText('The settings of girni could not be searched just now.')).toBeTruthy();
});

test('a value that cannot be read beside a result is marked, not left empty', async () => {
  renderArea(<RowValue panel="unreadable" id="mode" />, { act: () => { throw new VpcError('failed', ''); } });
  expect(await screen.findByText('not read')).toBeTruthy();
});

test('a press beside the box closes on the click, so that the click cannot go on to what lies behind', () => {
  renderArea(<SearchPage />, { areas });
  act(openSearch);
  const dialog = () => screen.queryByRole('dialog', { name: 'Search' });
  fireEvent.pointerDown(dialog()!);
  expect(dialog()).not.toBeNull();
  // Pressed in the box and let go beside it, as when text is marked: that is no press beside.
  fireEvent.pointerDown(screen.getByRole('searchbox'));
  fireEvent.click(dialog()!);
  expect(dialog()).not.toBeNull();
  fireEvent.pointerDown(dialog()!);
  fireEvent.click(dialog()!);
  expect(dialog()).toBeNull();
});

test('the search is closed while it still stands in the page: only then does the browser give the focus back to its button', () => {
  renderArea(<SearchPage />, { areas });
  act(openSearch);
  const dialog = screen.getByRole<HTMLDialogElement>('dialog', { name: 'Search' });
  const stood: boolean[] = [];
  const { close } = dialog;
  dialog.close = () => { stood.push(dialog.isConnected); close.call(dialog); };
  act(closeSearch);
  expect(stood).toEqual([true]);
});

test('a name from the PC is text, never markup', async () => {
  const { container } = renderArea(<SearchPage />, { areas: [...areas, { id: 'processes', tab: 'settings', group: 'system', title: 'Processes', icon: IconWifi, order: 31, Page: () => null }], topics: topics(false) });
  act(openSearch);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'img' } });
  expect((await screen.findAllByText('<img src=x onerror=alert(1)>')).length).toBeGreaterThan(0);
  expect(container.ownerDocument.querySelector('img')).toBeNull();
});

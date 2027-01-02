import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import { QuickGrid } from '../kit/Quick.tsx';
import { VpcError } from '../net/error.ts';
import { currentPath, replace } from '../state/nav.ts';
import { holdToConfirm, renderArea, sayYes, typePin } from '../testing.tsx';
import { acts, ROWS } from '../testing/fixtures.ts';
import type { AreaDef } from '../types/area.ts';
import type { LiveChange } from '../types/wire.ts';
import { SettingRows } from './SettingRows.tsx';

const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const show = (options: Parameters<typeof renderArea>[1] = {}, ids?: string[]) =>
  renderArea(<SettingRows panel="accessibility" ids={ids} />, { act: (id) => acts[id], ...options });
const written = (link: { ran: { id: string; args: any }[] }) => link.ran.filter(({ id }) => id !== 'settings.list');

afterEach(() => replace([]));

test('draws every kind of row, and those of `ids` alone and in that order', async () => {
  const all = show();
  for (const { label } of ROWS) expect((await screen.findAllByText(label)).length).toBeGreaterThan(0);
  expect(screen.getByText('This PC has no touchpad.')).toBeTruthy();
  expect(screen.queryByRole('switch', { name: 'Touchpad' })).toBeNull();
  all.unmount();
  show({}, ['style', 'a.motion']);
  await screen.findByText('Style');
  expect(document.body.textContent!.indexOf('Style')).toBeLessThan(document.body.textContent!.indexOf('Animations'));
  expect(screen.queryByText('Warmth')).toBeNull();
});

test('a switch moves when the PC has confirmed, and stays where it was when it refuses', async () => {
  let answer: (value: unknown) => void = () => {};
  const { link } = show({ act: (id) => (id === 'settings.set' ? new Promise((done, fail) => { answer = (value) => (value instanceof Error ? fail(value) : done(value)); }) : acts[id]) });
  const toggle = await screen.findByRole('switch', { name: 'Animations' });
  await click(toggle);
  expect(toggle.getAttribute('aria-checked')).toBe('true');
  expect(toggle.getAttribute('aria-busy')).toBe('true');
  await act(async () => answer(true));
  await waitFor(() => expect(toggle.getAttribute('aria-checked')).toBe('false'));
  expect(written(link)).toMatchObject([{ id: 'settings.set', args: { id: 'a.motion', value: 'false' } }]);
  await click(toggle);
  await act(async () => answer(new VpcError('failed', 'gsettings did not answer')));
  expect(await screen.findByText('gsettings did not answer')).toBeTruthy();
  expect(toggle.getAttribute('aria-checked')).toBe('false');
});

test('choice, slider, number and text send a value of their kind, a number not beyond its limits', async () => {
  const { link } = show();
  await click(await screen.findByRole('button', { name: /^Style/ }));
  await click(screen.getByRole('radio', { name: 'Dark' }));
  const slider = screen.getByRole('slider', { name: 'Warmth' });
  fireEvent.change(slider, { target: { value: '3000' } });
  await act(async () => { fireEvent.pointerUp(slider); });
  const size = screen.getByRole('textbox', { name: 'Text size' });
  fireEvent.change(size, { target: { value: '9' } });
  expect((button('Save') as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(size, { target: { value: '3' } });
  await click(button('Save'));
  const key = screen.getByRole('textbox', { name: 'Overview key' });
  fireEvent.change(key, { target: { value: 'Super_R' } });
  await click(button('Save'));
  await waitFor(() => expect(written(link).map(({ args }) => [args.id, args.value])).toEqual([
    ['style', '"prefer-dark"'], ['night.warmth', '3000'], ['a.text', '3'], ['overview_key', '"Super_R"'],
  ]));
});

test('a page may name its rows shorter, and a row without a default has nothing to reset to', async () => {
  const rows = [
    { id: 'app.firefox.sound', label: 'Firefox: sound', kind: 'toggle', value: true },
    { id: 'app.firefox.banners', label: 'Firefox: pop-ups', kind: 'toggle', value: false, default: false },
  ];
  renderArea(<SettingRows panel="notifications" title={({ label }) => label.replace('Firefox: ', '')} />, { act: (id) => (id === 'settings.list' ? rows : true) });
  expect(await screen.findByRole('switch', { name: 'Firefox: sound' })).toBeTruthy();          // the control says all of its name
  expect(screen.getByText('sound')).toBeTruthy();
  expect(screen.queryByText('Firefox: sound')).toBeNull();
  expect(button('More for Firefox: sound')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'More for Firefox: pop-ups' })).toBeNull();
});

test('a list is added to, reordered and saved, and a row marked `tap` asks first', async () => {
  const { link } = show();
  await click(await screen.findByRole('button', { name: /^Keyboard layouts/ }));
  await click(button(/^German/));
  await click(button('Move German up'));
  await click(button('Remove Hindi'));
  await click(button('Save'));
  expect(await screen.findByText('Change Keyboard layouts on mercy?')).toBeTruthy();
  expect(written(link)).toEqual([]);
  await sayYes();
  await waitFor(() => expect(written(link)).toMatchObject([{ args: { id: 'sources', value: '["us","de"]' } }]));
});

test('a row with an action of its own runs that one, with its level and its question', async () => {
  const { link } = show();
  await click(await screen.findByRole('switch', { name: 'Desktop sharing' }));
  expect(await screen.findByText(/^Turn on Desktop sharing on mercy\?/)).toBeTruthy();
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(written(link)).toMatchObject([{ id: 'sys.sharing', args: { service: 'rdp', on: true }, signed: true }]));
});

test('Reset asks, and the rows are read again', async () => {
  const { link } = show();
  await click(await screen.findByRole('button', { name: 'More for Animations' }));
  await click(button('Reset to the default'));
  expect(await screen.findByText('Reset Animations on mercy to the default?')).toBeTruthy();
  await sayYes();
  await waitFor(() => expect(link.ran.map(({ id }) => id)).toEqual(['settings.list', 'settings.reset', 'settings.list']));
});

test('while a change waits, rows that go back by themselves are grey; after it the rows are read again', async () => {
  const { link } = show();
  await screen.findByRole('textbox', { name: 'Text size' });
  const change: LiveChange = { id: 'c', kind: 'rev', what: 'Text size', net: false, seconds_left: 50, state: 'pending', keep_act: 'change.keep', endsAt: Date.now() + 50_000 };
  await act(async () => link.set({ changes: [change] }));
  expect(screen.queryByRole('textbox', { name: 'Text size' })).toBeNull();
  expect(screen.getByText('Keep or undo the change that is waiting first.')).toBeTruthy();
  await act(async () => link.set({ changes: [] }));
  expect(await screen.findByRole('textbox', { name: 'Text size' })).toBeTruthy();
  expect(link.ran.filter(({ id }) => id === 'settings.list')).toHaveLength(3);
});

test('what only a window on the PC can do leads to the live screen', async () => {
  show();
  await click(await screen.findByRole('button', { name: 'Open the live screen' }));
  expect(currentPath()).toEqual(['mercy', 'screen']);
});

test('a locked PC shows the way to unlock it in place of the rows', async () => {
  show({ unlocked: false, act: () => { throw new VpcError('locked', 'Locked'); } });
  await click(await screen.findByRole('button', { name: 'Unlock mercy' }));
  expect(await screen.findByText('The PIN of mercy')).toBeTruthy();
});

const quick = (label: string, order: number, more: object) => ({ order, Component: () => <span>{label}</span>, ...more });
const areas = [
  { id: 'sound', quick: [quick('Sound', 30, { home: 'all' }), quick('Lock', 80, { home: 'all' })] },
  { id: 'wifi', quick: [quick('Wi-Fi', 10, { home: 'own', needs: ['wifi'] }), quick('Night light', 40, {}), quick('Screens off', 70, { home: 'shared' })] },
].map((area, order) => ({ tab: 'settings', title: area.id, icon: () => null, order, Page: () => null, ...area })) as unknown as AreaDef[];

test.each([
  ['mercy', 'overview', 'Wi-FiSoundNight lightScreens offLock'], ['mercy', 'home', 'Wi-FiSoundLock'],
  ['girni', 'overview', 'SoundNight lightScreens offLock'], ['girni', 'home', 'SoundScreens offLock'],
] as const)('the quick switches of all areas stand in their order: %s, %s', (pc, where, expected) => {
  renderArea(<QuickGrid where={where} />, { pc, areas });
  expect(screen.getByRole('group', { name: 'Quick switches' }).textContent).toBe(expected);
});

test('the buttons among the quick switches stand together behind them, however many switches there are', () => {
  renderArea(<QuickGrid where="overview" />, { areas });
  const line = screen.getByText('Lock').parentElement!;
  expect(line.textContent).toBe('Screens offLock');
  expect(line.previousElementSibling!.textContent).toBe('Wi-FiSoundNight light');
});

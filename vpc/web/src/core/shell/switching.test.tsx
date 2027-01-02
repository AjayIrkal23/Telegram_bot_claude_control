import { act, fireEvent, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { currentPath, replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import type { AreaDef } from '../types/area.ts';

const page = (id: string, tab: AreaDef['tab'], order: number): AreaDef => ({ id, tab, title: id, group: 'system', icon: () => null, order, Page: () => <p>{id}</p> });
const areas = [
  page('overview', 'overview', 1), page('screen', 'screen', 2), page('terminal', 'terminal', 3), page('files', 'files', 4), page('containers', 'settings', 5),
  page('claude', 'settings', 6),
];
const click = (name: string) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const press = (key: string, more: object = {}) => {
  const event = new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...more });
  act(() => { document.body.dispatchEvent(event); });
  return event;
};
const wide = () => vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180);

beforeEach(() => { vi.spyOn(console, 'error').mockImplementation(() => {}); });
afterEach(() => { replace([]); vi.restoreAllMocks(); });

// What a path names after its page is a thing of one PC: its terminal t1 and its folder /home/mercy are not there on the other.
const MOVES = [
  [['terminal', 't1'], ['terminal']],
  [['screen', 'DP-4'], ['screen']],
  [['files', 'at', '/home/mercy/Downloads'], ['files']],
  [['files', 'code', '/home/mercy/app'], ['files']],
  [['files', 'trash'], ['files', 'trash']],
  [['settings', 'containers', 'ab12'], ['settings', 'containers']],
  [['settings', 'claude', 'project:9f'], ['settings', 'claude']],
  [['settings', 'paired', 'approve'], ['settings', 'paired']],
  [['overview', 'memory'], ['overview', 'memory']],
  [['settings'], ['settings']],
] as const;

test.each(MOVES)('the other PC opens at the same page, without the thing that only this one has: %j', async (from, to) => {
  renderApp(['mercy', ...from], { areas });
  await click('Switch to girni');
  expect(currentPath()).toEqual(['girni', ...to]);
});

test.each(MOVES)('so does the line at the top of a wide page, and the key 2: %j', async (from, to) => {
  wide();
  renderApp(['mercy', ...from], { areas });
  await click('girni');
  expect(currentPath()).toEqual(['girni', ...to]);
  await act(async () => { replace(['mercy', ...from]); });
  press('2');
  expect(currentPath()).toEqual(['girni', ...to]);
});

test('from four PCs the line at the top keeps the open one, and one mark opens the others', async () => {
  wide();
  renderApp(['mercy', 'files'], { areas, more: ['attic', 'shed'] });
  const names = screen.getByRole('navigation', { name: 'Your PCs' });
  expect([...names.querySelectorAll('button')].map((one) => one.getAttribute('aria-label'))).toEqual(['Home', 'mercy']);
  await click('Switch to another PC');
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: /shed$/ })); });
  expect(currentPath()).toEqual(['shed', 'files']);
});

test('the line at the top of a phone names the part and, below it, the PC', () => {
  renderApp(['girni', 'files'], { areas });
  const top = screen.getByRole('heading', { name: 'Files' });
  expect(top.nextElementSibling!.textContent).toBe('girni');
});

test('the PC that is open already keeps what it shows', async () => {
  renderApp(['mercy', 'terminal', 't1'], { areas });
  press('1');
  expect(currentPath()).toEqual(['mercy', 'terminal', 't1']);
});

test('without a chosen PC a button for all of them opens at one that this device is connected to', async () => {
  wide();
  const { links } = renderApp([], { areas });
  await act(async () => { links.mercy.set({ state: 'unpaired', ready: null }); });
  await click('Activity');
  expect(currentPath()).toEqual(['girni', 'settings', 'activity']);
  const top = () => within(screen.getByRole('banner')).getByRole('button', { name: 'Activity' }).getAttribute('aria-current');
  expect(top()).toBe('page');                                                  // a press on it there does nothing, so it says so
  await act(async () => { replace([]); });
  press('?');
  expect(currentPath()).toEqual(['girni', 'settings', 'app']);
  expect(top()).toBeNull();
  await act(async () => { replace([]); });
  press('g');
  press('t');
  expect(currentPath()).toEqual(['girni', 'terminal']);
});

test('the same button on a phone', async () => {
  const { links } = renderApp([], { areas });
  await act(async () => { links.mercy.set({ state: 'unpaired', ready: null }); });
  await click('Activity');
  expect(currentPath()).toEqual(['girni', 'settings', 'activity']);
});

test('keys with Alt belong to the browser and the PC, all but Alt and the arrow that go back', () => {
  renderApp(['mercy', 'files'], { areas });
  for (const key of ['2', '?', '/', 'L', 'Escape']) {
    expect(press(key, { altKey: true, shiftKey: key === 'L' }).defaultPrevented).toBe(false);
    expect(currentPath()).toEqual(['mercy', 'files']);
  }
  expect(document.querySelector('dialog[open]')).toBeNull();
  expect(press('ArrowLeft', { altKey: true }).defaultPrevented).toBe(true);
  expect(currentPath()).toEqual([]);
});

test('no key moves the page under a sheet that is open', async () => {
  renderApp([], { areas });
  await click('More for mercy');
  press('2');
  press('?');
  expect(currentPath()).toEqual([]);
});

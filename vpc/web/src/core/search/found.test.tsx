import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { currentPath, replace } from '../state/nav.ts';
import { getPref, setPref } from '../state/prefs.ts';
import { renderArea, typePin } from '../testing.tsx';
import { acts, topics } from '../testing/fixtures.ts';
import type { AreaDef } from '../types/area.ts';
import { closeSearch, openSearch } from './open.ts';
import { SearchPage } from './SearchPage.tsx';

const page = (id: string, title: string, order: number, search?: AreaDef['search']): AreaDef => ({ id, title, order, search, tab: 'settings', group: 'system', icon: () => null, Page: () => null });
const areas = [page('apps', 'Apps', 1), page('services', 'Services', 2), page('wifi', 'Wi-Fi', 3), page('accessibility', 'Accessibility', 4)];
const show = (more: Parameters<typeof renderArea>[1] = {}) => {
  const view = renderArea(<SearchPage />, { areas, act: (id) => acts[id], topics: topics(false), ...more });
  act(openSearch);
  return view;
};
const type = (value: string) => act(async () => { fireEvent.change(screen.getByRole('searchbox'), { target: { value } }); });
const key = (name: string) => act(async () => { fireEvent.keyDown(screen.getByRole('searchbox'), { key: name }); });
const enter = () => act(async () => { fireEvent.submit(screen.getByRole('search')); });
const under = (title: string) => within(screen.getByRole('region', { name: title })).getAllByRole('listitem').map((one) => one.querySelector('b')!.textContent);

beforeEach(() => { replace([]); });
afterEach(() => { act(() => { closeSearch(); for (const name of ['pins', 'recent', 'uses']) setPref(`search.${name}`, undefined); }); });

test('what he pinned by its name stands under Pinned before he types: a program, a network, a service', async () => {
  show();
  await type('firefox');
  await act(async () => { fireEvent.click((await screen.findAllByRole('button', { name: 'Pin Firefox' }))[0]); });
  await type('home 5g');
  await act(async () => { fireEvent.click((await screen.findAllByRole('button', { name: 'Pin Home 5G' }))[0]); });
  await type('cups');
  await act(async () => { fireEvent.click((await screen.findAllByRole('button', { name: 'Pin cups.service' }))[0]); });
  await type('');
  expect(under('Pinned')).toEqual(['Firefox', 'Home 5G', 'cups.service']);
});

test('what he opened by its name stands under Recent the next time', async () => {
  show();
  await type('nautilus');
  await type('files');
  await act(async () => { fireEvent.click((await screen.findAllByRole('button', { name: /^Files/ }))[0]); });
  expect(currentPath()).toEqual(['mercy', 'settings', 'apps']);
  act(openSearch);
  expect(under('Recent')).toEqual(['Files']);
});

test('a PC that is locked or does not answer is named, so that nobody takes "nothing" for an answer', async () => {
  const { links } = show({ unlocked: false });
  await act(async () => { links.girni.set({ state: 'offline' }); });
  expect(screen.queryByText(/is locked/)).toBeNull();
  await type('animations');
  expect(screen.getByText('mercy is locked: only its pages and actions are searched.')).toBeTruthy();
  expect(screen.getByText('girni does not answer: only its pages and actions are searched.')).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Unlock mercy' })); });
  await typePin();
  expect(await screen.findByRole('switch', { name: 'Animations' })).toBeTruthy();
  expect(screen.queryByText(/mercy is locked/)).toBeNull();
});

test('the marked result stays the one that Enter opens when later results come in above it', async () => {
  const { links } = show({ topics: { ...topics(false), apps: { rows: [] } } });
  await type('cu');
  await waitFor(() => expect(screen.getAllByText('cups.service')).toHaveLength(2));
  await key('ArrowDown');
  const marked = () => document.querySelector('[data-here] [data-pc]')?.getAttribute('data-pc');
  expect(marked()).toBe('girni');
  await act(async () => { links.mercy.tell('apps', { rows: [{ id: 'cu', name: 'Cu' }] }); });
  expect(marked()).toBe('girni');
  await enter();
  expect(currentPath()).toEqual(['girni', 'settings', 'services']);
});

test('with two PCs each result says in words which of them it is of', async () => {
  show();
  await type('accessibility');
  const lines = screen.getAllByText('Accessibility', { selector: 'b' }).map((one) => one.nextElementSibling!.textContent);
  expect(lines).toEqual(['mercy · Settings › System › Accessibility', 'girni · Settings › System › Accessibility']);
});

test('an action that no page can do is not offered', async () => {
  show();
  await type('web login');
  expect(screen.getByText('Nothing called "web login".')).toBeTruthy();
  await type('lock everything');
  expect(screen.getAllByText('Lock everything')).toHaveLength(2);         // of the same page, and there it can be done
});

test('a minute of values that comes at once while he searches does not end the app', async () => {
  const { links } = show();
  await type('fire');
  const broke = vi.fn((event: Event) => event.preventDefault());
  window.addEventListener('error', broke);
  vi.spyOn(console, 'error').mockImplementation(() => {});
  // Without `act`, which would put all of them into one drawing: a browser draws after each message.
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', false);
  for (let n = 0; n < 120; n += 1) {
    links.mercy.tell('services', { rows: [{ unit: `fire-${n}.service`, desc: '' }] });
    await Promise.resolve();
  }
  await new Promise((done) => { setTimeout(done, 50); });
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  window.removeEventListener('error', broke);
  expect(broke).not.toHaveBeenCalled();
  expect(await screen.findByText('fire-119.service')).toBeTruthy();
});

test('how often he used what is kept as far as a PC takes it, and the newest is never what is left out', async () => {
  const { link } = show();
  act(() => setPref('search.uses', Object.fromEntries(Array.from({ length: 200 }, (_, i) => [`services:a-unit-with-a-rather-long-name-${i}.service`, 9]))));
  await type('firefox');
  await screen.findAllByRole('button', { name: /^Firefox/ });
  await enter();
  const sent = link.ran.filter(({ id, args }) => id === 'vpc.prefs.set' && args.key === 'search.uses').at(-1)!.args.value as string;
  expect(sent.length).toBeLessThanOrEqual(4000);
  expect(JSON.parse(sent)).toMatchObject({ 'apps:firefox.desktop': 1 });
});

test('what is on one PC only is found on that PC only, two of the same name are two, and what came since is there the next time', async () => {
  const projects = [{ label: 'shop', words: 'project', path: ['files', 'code', '/a/shop'], pc: 'mercy' }, { label: 'shop', words: 'project', path: ['files', 'code', '/b/shop'], pc: 'mercy' }];
  const code = { ...page('code', 'Code', 1), tab: 'files' as const, get search() { return [...projects]; } };
  show({ areas: [{ ...page('files', 'Files', 1), tab: 'files' }, code] });
  await type('shop');
  const pcs = () => screen.getAllByRole('button', { name: /^shop/ }).map((one) => one.closest('[data-pc]')!.getAttribute('data-pc'));
  expect(pcs()).toEqual(['mercy', 'mercy']);
  await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'Pin shop' })[1]); });
  expect(screen.getAllByRole('button', { name: 'Unpin shop' })).toHaveLength(1);
  act(closeSearch);
  projects.push({ label: 'shop', words: 'project', path: ['files', 'code', '/c/shop'], pc: 'girni' });
  act(openSearch);
  await type('shop');
  expect(pcs().sort()).toEqual(['girni', 'mercy', 'mercy']);
  await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: /^shop/ }).find((one) => one.closest('[data-pc="girni"]'))!); });
  expect(currentPath()).toEqual(['girni', 'files', 'code', '/c/shop']);
});

test('a lock while the search is open takes away what only an unlocked PC tells: its projects and its settings', async () => {
  let open = true;
  const code = { ...page('code', 'Code', 1), tab: 'files' as const, get search() { return open ? [{ label: 'secret-plan', words: 'project', path: ['files', 'code', '/s'], pc: 'mercy' }] : []; } };
  const { links } = show({ areas: [{ ...page('files', 'Files', 1), tab: 'files' }, code, ...areas] });
  await type('secret');
  expect(screen.getByText('secret-plan')).toBeTruthy();
  open = false;
  await act(async () => { links.mercy.set({ unlocked: false }); links.girni.set({ unlocked: false }); });
  expect(screen.queryByText('secret-plan')).toBeNull();
  await type('animations');
  expect(screen.queryByRole('switch', { name: 'Animations' })).toBeNull();
  expect(screen.queryByText('Animations')).toBeNull();
});

test('a pin on a part of a page is kept by its name:another part before it does not take its place', async () => {
  const part = (label: string) => ({ label, words: '', path: ['settings', 'claude', label] });
  const first = show({ areas: [page('claude', 'Claude', 1, [part('Accounts')])] });
  await type('accounts');
  await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'Pin Accounts' })[0]); });
  const kept = getPref<string[]>('search.pins', []);
  first.unmount();
  show({ areas: [page('claude', 'Claude', 1, [part('Repositories'), part('Accounts')])] });
  act(() => setPref('search.pins', kept));
  expect(under('Pinned')).toEqual(['Accounts']);
});

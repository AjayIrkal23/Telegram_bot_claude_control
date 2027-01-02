import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test } from 'vitest';
import { closeSearch, openSearch } from '../../core/search/open.ts';
import { SearchPage } from '../../core/search/SearchPage.tsx';
import { currentPath, replace } from '../../core/state/nav.ts';
import { renderArea } from '../../core/testing.tsx';
import type { AreaDef } from '../../core/types/area.ts';
import code from './index.tsx';
import { keep, readKept } from './lib/kept.ts';

const FILES: AreaDef = { id: 'files', tab: 'files', title: 'Files', icon: () => null, order: 40, Page: () => null };
const at = (root: string) => ({ root, name: root.split(/[\\/]/).at(-1)!, git: true });
const last = (pc: string, ...roots: string[]) => keep(pc, { ...readKept(pc), recent: roots.map(at) });

beforeEach(() => { localStorage.clear(); replace([]); });
afterEach(() => { act(closeSearch); });

const look = async (value: string, unlocked = true) => {
  renderArea(<SearchPage />, { areas: [FILES, code], unlocked });
  act(openSearch);
  await act(async () => { fireEvent.change(screen.getByRole('searchbox'), { target: { value } }); });
  return screen.queryAllByRole('button', { name: /^(shop|face)/ }).map((one) => `${one.closest('[data-pc]')!.getAttribute('data-pc')}: ${one.querySelector('b')!.textContent}`);
};

test('the search of the app finds the projects that were open last, each on its PC, and opens them there', async () => {
  last('mercy', '/home/mercy/face_detect');
  last('girni', '/srv/shop');
  expect(await look('code project')).toEqual(expect.arrayContaining(['mercy: face_detect', 'girni: shop']));
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: /^shop/ })); });
  expect(currentPath()).toEqual(['girni', 'files', 'code', '/srv/shop']);
});

test('two projects of one name say in which folder each lies, on Windows too', async () => {
  last('mercy', '/home/mercy/old/shop', '/home/mercy/new/shop', '/home/mercy/face_detect');
  last('girni', 'C:\\Users\\me\\a\\shop', 'C:\\Users\\me\\b\\shop');
  expect((await look('project')).sort()).toEqual(['girni: shop, a', 'girni: shop, b', 'mercy: face_detect', 'mercy: shop, new', 'mercy: shop, old']);
});

test('a locked PC names no project', async () => {
  last('mercy', '/home/mercy/face_detect');
  expect(await look('face', false)).toEqual([]);
});

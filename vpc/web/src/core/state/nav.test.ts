import { expect, test } from 'vitest';
import type { AreaDef } from '../types/area.ts';
import { startApp } from './app.ts';
import { firstPath } from './nav.ts';

const names = ['mercy', 'girni'];

test.each([
  ['', []],
  ['?pc=girni', ['girni', 'overview']],
  ['?pc=girni&view=screen', ['girni', 'screen']],
  ['?view=activity', ['mercy', 'settings', 'activity']],
  ['?pc=girni&view=wifi', ['girni', 'settings', 'wifi']],
  ['?pc=girni&view=approve', ['girni', 'settings', 'paired', 'approve']],
  ['?pc=girni&view=share', ['girni', 'files', 'share']],
  ['?view=lock', []],
  ['?pc=somebody', []],
  ['?pc=girni&view=nonsense', []],
  ['?pc=girni&view=../../x', []],
  ['?view=', []],
])('the address %s opens its page', (search, path) => {
  startApp({ pc: 'mercy', build: '1', bot: '', caa: true, pcs: [] }, [], ['overview', 'screen', 'files', 'wifi'].map((id) => ({ id, order: 1 }) as AreaDef));
  expect(firstPath(search, names)).toEqual(path);
});

test('a page of an area that this app does not have is Home', () => {
  startApp({ pc: 'mercy', build: '1', bot: '', caa: true, pcs: [] }, [], []);
  expect(firstPath('?view=wifi', names)).toEqual([]);
  expect(firstPath('?view=share', names)).toEqual([]);
  expect(firstPath('?view=paired', names)).toEqual(['mercy', 'settings', 'paired']);
});

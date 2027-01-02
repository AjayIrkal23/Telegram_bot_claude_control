import { afterEach, expect, test, vi } from 'vitest';
import type { AreaDef } from '../types/area.ts';
import type { Pc } from '../types/pc.ts';
import { startApp } from './app.ts';
import { back, currentPath, firstPath, go, replace, startNav } from './nav.ts';

const names = ['mercy', 'girni'];

test.each([
  ['', []],
  ['?pc=girni', ['girni', 'overview']],
  ['?pc=girni&view=screen', ['girni', 'screen']],
  ['?view=activity', ['mercy', 'settings', 'activity']],
  ['?pc=girni&view=wifi', ['girni', 'settings', 'wifi']],
  ['?pc=girni&view=pcs', ['girni', 'settings', 'pcs']],
  ['?pc=girni&view=approve', ['girni', 'settings', 'paired', 'approve']],
  ['?pc=girni&view=share', ['girni', 'files', 'share']],
  ['?view=lock', []],
  ['?pc=somebody', []],
  ['?pc=girni&view=nonsense', []],
  ['?pc=girni&view=../../x', []],
  ['?view=', []],
  ['?pc=girni&view=code', []],               // the editor stands inside Files: no address opens it
])('the address %s opens its page', (search, path) => {
  const areas = [['overview', 'overview'], ['screen', 'screen'], ['files', 'files'], ['code', 'files'], ['wifi', 'settings']];
  startApp({ pc: 'mercy', build: '1', bot: '', caa: true, pcs: [] }, [], areas.map(([id, tab]) => ({ id, tab, order: 1 }) as AreaDef));
  expect(firstPath(search, names)).toEqual(path);
});

/** A browser first photographs the old page and draws the new one some frames later: `drawAll` is that moment. */
function slowMoves(): { drawAll: () => void } {
  const waiting: (() => void)[] = [];
  Object.assign(document, { startViewTransition: (draw: () => void) => { waiting.push(draw); return { ready: Promise.resolve() }; } });
  return { drawAll: () => waiting.splice(0).forEach((draw) => draw()) };
}
const settled = () => vi.waitFor(() => new Promise((done) => { setTimeout(done, 30); }));
const open = (path: string[]) => { history.replaceState(null, ''); startNav(path); };

afterEach(() => { Reflect.deleteProperty(document, 'startViewTransition'); });

test('after a PC was renamed the address of the open page follows, without a new entry and without leaving it', async () => {
  const start = (name: string) => startApp({ pc: name, build: '1', bot: '', caa: true, pcs: [{ name, host: 'pc-two.example.in' } as Pc] }, [], []);
  start('girni');
  open([]);
  go(['girni', 'files']);
  go(['girni', 'terminal']);
  const entries = history.length;
  start('workshop');                // the page is loaded anew with the new list; the browser keeps what it had of the page
  startNav([]);
  expect(currentPath()).toEqual(['workshop', 'terminal']);
  expect(history.length).toBe(entries);
  back();                           // the page before carries the new name too
  await vi.waitFor(() => expect(currentPath()).toEqual(['workshop', 'files']));
});

test('a row that is tapped twice before its page is there opens it once: Back leads out of it at the first tap', async () => {
  const { drawAll } = slowMoves();
  open([]);
  go(['mercy', 'files']);
  go(['mercy', 'files']);
  drawAll();
  expect(currentPath()).toEqual(['mercy', 'files']);
  back();
  await settled();
  drawAll();
  expect(currentPath()).toEqual([]);
});

test('a page that puts another in its place at once keeps the way back to where he came from', async () => {
  const { drawAll } = slowMoves();
  open(['girni', 'files']);
  go(['mercy', 'terminal', 't1']);
  replace(['mercy', 'terminal']);
  drawAll();
  expect(currentPath()).toEqual(['mercy', 'terminal']);
  back();
  await settled();
  drawAll();
  expect(currentPath()).toEqual(['girni', 'files']);
});

test('Back pressed twice quickly goes back one page at a time and never out of the app', async () => {
  const { drawAll } = slowMoves();
  const goBack = vi.spyOn(history, 'back');
  open([]);
  go(['mercy', 'files']);
  drawAll();
  goBack.mockClear();
  back();
  back();                                    // the browser has not told of the first one yet
  expect(goBack).toHaveBeenCalledTimes(1);
  await settled();
  back();                                    // told, and not drawn yet: he is Home, there is nothing behind it
  expect(goBack).toHaveBeenCalledTimes(1);
  drawAll();
  expect(currentPath()).toEqual([]);
  goBack.mockRestore();
});

test('a page of an area that this app does not have is Home', () => {
  startApp({ pc: 'mercy', build: '1', bot: '', caa: true, pcs: [] }, [], []);
  expect(firstPath('?view=wifi', names)).toEqual([]);
  expect(firstPath('?view=share', names)).toEqual([]);
  expect(firstPath('?view=paired', names)).toEqual(['mercy', 'settings', 'paired']);
});

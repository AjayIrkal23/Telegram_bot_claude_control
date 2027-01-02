import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { afterReload, checkBuild, newBuild, notArrived, OWN_BUILD, reload, watchBuild } from '../shell/newBuild.ts';
import { getConfig, startApp } from '../state/app.ts';
import { holdPage } from '../state/hold.ts';
import { present } from '../state/overlays.ts';
import { replace } from '../state/nav.ts';
import { Sheet } from '../kit/Sheet.tsx';
import { renderApp, sayYes } from '../testing.tsx';
import type { News } from '../types/pc.ts';
import { later } from './NewVersion.tsx';

const TITLE = 'New version of Docketrun Assist';
const LINE = 'New version, when you are finished here';
const dialog = () => screen.queryByRole('dialog', { name: TITLE });
const click = (name: string) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
/** What `config.json` of the PC says from now on. */
const delivers = (build: unknown, changes?: News[]) => vi.stubGlobal('fetch', vi.fn(async () => Response.json({ build, changes })));
const look = () => act(async () => { await checkBuild(); });
const NEWS: News[] = [
  { build: '2099-02-01.10', what: ['Ten', 'Ten more'] }, { build: '2099-02-01.9', what: ['Nine'] }, { build: OWN_BUILD, what: ['What runs here'] }, { build: '2020-01-01.1', what: ['Old'] },
];

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true }); });
afterEach(() => {
  newBuild.set(null);
  notArrived.set(false);
  later.set(false);
  replace([]);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test('the dialog names what is new since the version that runs here, the newest first', async () => {
  delivers('2099-02-01.10', NEWS);
  renderApp([]);
  await look();
  expect([...dialog()!.querySelectorAll('li')].map((one) => one.textContent)).toEqual(['Ten', 'Ten more', 'Nine']);
});

test('at most ten lines, and without any it still says what it is', async () => {
  delivers('2099-02-01.10', [{ build: '2099-02-01.10', what: Array.from({ length: 14 }, (_, i) => `line ${i}`) }]);
  renderApp([]);
  await look();
  expect(dialog()!.querySelectorAll('li')).toHaveLength(10);
  delivers('2020-01-01.1');
  await look();                                                 // an older one: the installer went back
  expect(dialog()!.textContent).toContain('mercy now delivers version 2020-01-01.1 of this page.');
});

test('the dialog speaks of his one PC by its name', async () => {
  delivers('2099-02-01.10', NEWS);
  const { link } = renderApp([]);
  startApp(getConfig(), [link], []);
  await look();
  expect(dialog()!.textContent).toContain('Everything that runs on mercy goes on.');
});

test.each([[OWN_BUILD], ['test'], [''], [undefined], ['2099-01-01'], ['2099-01-01.1<b>'], [7]])('build %s is no new version', async (build) => {
  delivers(build, NEWS);
  renderApp([]);
  await look();
  expect(dialog()).toBeNull();
  expect(screen.queryByText(LINE)).toBeNull();
});

test('while something is held only a line says it, and the dialog comes when the last hold ends', async () => {
  delivers('2099-02-01.10', NEWS);
  renderApp([]);
  const [terminal, upload] = [holdPage(), holdPage()];
  await look();
  expect(dialog()).toBeNull();
  expect(screen.getByText(LINE)).toBeTruthy();
  await act(async () => terminal());
  expect(dialog()).toBeNull();
  await act(async () => upload());
  expect(dialog()).not.toBeNull();
  expect(screen.queryByText(LINE)).toBeNull();
});

test('it does not lie over a sheet that is open, and comes when that has gone', async () => {
  delivers('2099-02-01.10', NEWS);
  renderApp([]);
  let close = () => {};
  await act(async () => { void present<void>((done) => { close = () => done(); return <Sheet open title="The PIN of mercy" onClose={close} />; }); });
  await look();
  expect(dialog()).toBeNull();
  expect(screen.getByText(LINE)).toBeTruthy();
  await act(async () => { close(); await vi.advanceTimersByTimeAsync(600); });
  expect(dialog()).not.toBeNull();
});

test('it never interrupts somebody who types', async () => {
  delivers('2099-02-01.10', NEWS);
  renderApp([]);
  const field = document.body.appendChild(document.createElement('textarea'));
  await act(async () => { field.focus(); await vi.advanceTimersByTimeAsync(10); });
  await look();
  expect(dialog()).toBeNull();
  await act(async () => { field.blur(); await vi.advanceTimersByTimeAsync(10); });
  expect(dialog()).not.toBeNull();
  field.remove();
});

test('Later is silent for four hours', async () => {
  delivers('2099-02-01.10', NEWS);
  renderApp([]);
  await look();
  await click('Later');
  await act(async () => { await vi.advanceTimersByTimeAsync(3.9 * 3_600_000); });
  await look();
  expect(dialog()).toBeNull();
  expect(screen.queryByText(LINE)).toBeNull();
  await act(async () => { await vi.advanceTimersByTimeAsync(0.2 * 3_600_000); });
  expect(dialog()).not.toBeNull();
});

test('nothing loads the page anew but his tap', async () => {
  const before = { ...window.location };
  const loaded = vi.fn();
  vi.stubGlobal('location', { ...before, reload: loaded });
  delivers('2099-02-01.10', NEWS);
  renderApp([]);
  await look();
  await act(async () => { await vi.advanceTimersByTimeAsync(9 * 3_600_000); });
  expect(loaded).not.toHaveBeenCalled();
  await click('Update now');
  expect(loaded).toHaveBeenCalledTimes(1);
});

test('This app shows both versions and the button all the time, and asks first when something is open', async () => {
  const loaded = vi.fn();
  vi.stubGlobal('location', { ...window.location, reload: loaded });
  delivers('2099-02-01.10', NEWS);
  renderApp(['mercy', 'settings', 'app']);
  expect(screen.queryByRole('button', { name: 'Update now' })).toBeNull();
  const end = holdPage();
  await look();
  expect(screen.getByText(`${OWN_BUILD}. mercy has 2099-02-01.10.`)).toBeTruthy();
  await click('Update now');
  expect(screen.getByText(/^Something is still open here\. What runs on a PC goes on\./)).toBeTruthy();
  await click('Cancel');
  await act(async () => { await vi.advanceTimersByTimeAsync(400); });          // the question has gone
  expect(loaded).not.toHaveBeenCalled();
  await click('Update now');
  await sayYes();
  expect(loaded).toHaveBeenCalledTimes(1);
  // The browser does not ask a second time.
  expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(true);
  end();
});

test('an upload that begins while the dialog is open is not broken off without a word', async () => {
  const loaded = vi.fn();
  vi.stubGlobal('location', { ...window.location, reload: loaded });
  delivers('2099-02-01.10', NEWS);
  renderApp([]);
  await look();
  expect(dialog()).not.toBeNull();
  const end = holdPage();
  await click('Update now');
  expect(screen.getByText(/An upload stops: choose the same file again/)).toBeTruthy();
  expect(loaded).not.toHaveBeenCalled();
  end();
});

test('a browser that is connected only for today is not asked: it would have to be connected anew', async () => {
  delivers('2099-02-01.10', NEWS);
  const { link } = renderApp(['mercy', 'settings', 'app']);
  await act(async () => link.set({ guest: true }));
  await look();
  expect(dialog()).toBeNull();
  await click('Update now');
  expect(screen.getByText(/it has to be connected again/)).toBeTruthy();
});

test('after the update "Updated." is said once; a page that is still the old one says so and does not ask again', async () => {
  expect(afterReload()).toBeNull();
  vi.stubGlobal('location', { ...window.location, reload: vi.fn() });
  reload();
  sessionStorage.setItem('vpc.update', '2020-01-01.1');         // the script that runs now is another one
  expect(afterReload()).toBe(true);
  expect(afterReload()).toBeNull();
  reload();
  expect(afterReload()).toBe(false);
  delivers('2099-02-01.10', NEWS);
  renderApp([]);
  await look();
  expect(dialog()).toBeNull();
  expect(screen.getByText('The new version did not arrive. Try again later.')).toBeTruthy();
});

test('it is looked for every ten minutes while somebody looks, and when he comes back, at most once a minute', async () => {
  delivers(OWN_BUILD);
  startApp({ pc: 'mercy', build: '1', bot: '', caa: true, pcs: [] }, [], []);
  let state = 'visible';
  vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => state as DocumentVisibilityState);
  const see = async (next: string) => { state = next; document.dispatchEvent(new Event('visibilitychange')); await vi.advanceTimersByTimeAsync(0); };
  watchBuild();
  const asked = () => vi.mocked(fetch).mock.calls.length;
  await vi.advanceTimersByTimeAsync(31 * 60_000);
  expect(asked()).toBe(3);
  expect(vi.mocked(fetch).mock.calls[0]).toEqual(['/config.json', { cache: 'no-store' }]);
  await see('hidden');
  await vi.advanceTimersByTimeAsync(25 * 60_000);
  expect(asked()).toBe(3);
  await see('visible');
  expect(asked()).toBe(4);
  await see('hidden');
  await see('visible');
  expect(asked()).toBe(4);
});

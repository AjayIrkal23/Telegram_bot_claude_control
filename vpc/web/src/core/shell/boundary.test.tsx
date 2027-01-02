import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { useTopic } from '../state/hooks.ts';
import { replace } from '../state/nav.ts';
import { toasts } from '../state/overlays.ts';
import { renderApp } from '../testing.tsx';
import type { AreaDef } from '../types/area.ts';
import { newBuild, watchBuild } from './newBuild.ts';

const click = (name: string) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const files = (Page: AreaDef['Page']): AreaDef => ({ id: 'files', tab: 'files', group: 'system', title: 'Files', icon: () => null, order: 20, Page });

beforeEach(() => { vi.spyOn(console, 'error').mockImplementation(() => {}); });
afterEach(() => { replace([]); newBuild.set(null); toasts.set([]); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

// Chrome, Firefox and Safari say it each in their own words.
test.each([
  'Failed to fetch dynamically imported module: https://pc.docketrun.in/assets/FilesPage-1.js', 'error loading dynamically imported module: x', 'Importing a module script failed.',
])('a page whose file did not come starts the app again, and only when the PC answers: %s', async (message) => {
  const loaded = vi.fn();
  const gone = () => new TypeError('Failed to fetch');
  // Refused twice: the look for a newer version when the page shows the sentence, and his first tap.
  const fetched = vi.fn().mockRejectedValueOnce(gone()).mockRejectedValueOnce(gone()).mockImplementation(async () => new Response('{}'));
  vi.stubGlobal('location', { ...window.location, reload: loaded });
  vi.stubGlobal('fetch', fetched);
  renderApp(['mercy', 'files'], { areas: [files(() => { throw new TypeError(message); })] });
  expect(screen.getByText('This page could not be loaded.')).toBeTruthy();
  await click('Load the app again');
  expect(loaded).not.toHaveBeenCalled();                 // without a connection an empty window would stand there
  expect(screen.getByText('There is no connection just now.')).toBeTruthy();
  await click('Load the app again');
  expect(loaded).toHaveBeenCalledTimes(1);
});

const NEWER = 'Docketrun Assist is newer now. Load it again.';
const newerVersion = () => vi.fn(async () => new Response(JSON.stringify({ build: '2999-01-01.1', changes: [] })));

test('after an update a page whose part is gone says that the app is newer now', async () => {
  const loaded = vi.fn();
  vi.stubGlobal('location', { ...window.location, reload: loaded });
  vi.stubGlobal('fetch', newerVersion());
  renderApp(['mercy', 'files'], { areas: [files(() => { throw new TypeError('Importing a module script failed.'); })] });
  expect(await screen.findByText(NEWER)).toBeTruthy();
  await click('Load it again');
  expect(loaded).toHaveBeenCalledTimes(1);
});

test('a part of a page that is gone after an update is said once, also when no page says it', async () => {
  vi.stubGlobal('fetch', newerVersion());
  renderApp(['mercy', 'files'], { areas: [files(() => <p>folder</p>)] });
  watchBuild();
  await act(async () => { window.dispatchEvent(new Event('vite:preloadError')); });
  expect(toasts.get().map((line) => line.text)).toEqual([NEWER]);
});

test('any other fault opens the page again without a new start', async () => {
  let broken = true;
  renderApp(['mercy', 'files'], { areas: [files(() => { if (broken) throw new Error('x'); return <p>folder</p>; })] });
  expect(screen.getByText('This page stopped because of a fault in the app.')).toBeTruthy();
  broken = false;
  await click('Open it again');
  expect(screen.getByText('folder')).toBeTruthy();
});

// The last value of a topic is kept for a page that he comes back to: with the same one it would stop for ever.
test('a page that stopped because of a value of the PC reads it anew, and says it when it stops again', async () => {
  let value = { broken: true };
  const Page = () => { if (useTopic<{ broken: boolean }>('slow').data?.broken) throw new Error('x'); return <p>folder</p>; };
  renderApp(['mercy', 'files'], { areas: [files(Page)], topics: { slow: () => value } });
  await click('Open it again');
  expect(toasts.get().map((line) => line.text)).toEqual(['This page stopped again.']);
  value = { broken: false };
  await click('Open it again');
  expect(screen.getByText('folder')).toBeTruthy();
});

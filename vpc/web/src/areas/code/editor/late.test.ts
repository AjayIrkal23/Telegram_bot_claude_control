import { afterEach, expect, test, vi } from 'vitest';
import { newBuild } from '../../../core/shell/newBuild.ts';
import { toasts } from '../../../core/state/overlays.ts';
import { late } from './late.ts';

afterEach(() => { newBuild.set(null); toasts.set([]); vi.unstubAllGlobals(); });

const gone = () => Promise.reject(new TypeError('Failed to fetch dynamically imported module: x.js'));
const answers = (build: string) => vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ build, changes: [] }))));

test('a part that does not come because the PC does not answer is said', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));
  expect(await late(gone())).toBeNull();
  expect(toasts.get().map((line) => line.text)).toEqual(['This part of the app did not load. Try it again when the connection is back.']);
});

test('after an update the core says that the app is newer, and this stays silent', async () => {
  answers('2999-01-01.1');
  expect(await late(gone())).toBeNull();
  expect(toasts.get()).toEqual([]);
});

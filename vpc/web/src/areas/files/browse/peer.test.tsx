import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { setPref } from '../../../core/index.ts';
import { VpcError } from '../../../core/net/error.ts';
import { currentPath } from '../../../core/state/nav.ts';
import { BOTH } from '../lib/pane.ts';
import { emptyQueue, openApp, sheet } from '../transfers/testing/page.tsx';

beforeEach(() => { vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 1440); setPref(BOTH, true); });
afterEach(async () => { await emptyQueue(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it.each([
  ['may not be read', (): never => { throw new VpcError('refused', 'You may not read this folder.', { reason: 'permission' }); }],
  ['has not come yet', () => new Promise(() => {})],
])('asks for the folder when the other half stands on one that %s, and copies into none that was there before', async (_why, raw) => {
  const pcs = await openApp(['girni', 'files'], {
    before: ({ girni }) => {
      const list = girni.more['files.list'] as (args: { path: string }) => unknown;
      girni.more['files.list'] = (args: { path: string }) => (args.path === '/home/mercy/photos/raw' ? raw() : list(args));
    },
  });
  pcs.mercy.more['files.download'] = () => ({ url: '/dl/D0', name: 'x', id: 'd' });
  vi.stubGlobal('fetch', vi.fn(async (address: string) => Response.json({ id: new URL(address).searchParams.get('copy') })));
  const halves = () => [...document.querySelectorAll('header h1')].map((name) => within(name.closest('header')!.parentElement!));
  await waitFor(() => expect(halves()).toHaveLength(2), { timeout: 5000 });
  fireEvent.click(await halves()[1].findByLabelText('photos, folder'));
  await waitFor(() => expect(currentPath()).toEqual(['girni', 'files', 'at', '/home/mercy/photos']));
  fireEvent.click(await halves()[1].findByLabelText('raw, folder'));
  await waitFor(() => expect(Boolean(halves()[1].queryByLabelText('raw, folder'))).toBe(false));   // the list of photos is off the page
  fireEvent.click(await halves()[0].findByLabelText('Select notes.txt'));
  // The other PC is still there: "Move to…" must not come and go with each folder that its half opens.
  expect(Boolean(screen.queryByText('Move to…'))).toBe(false);
  fireEvent.click(await screen.findByText('Copy to girni'));
  await screen.findByRole('dialog');
  expect(sheet().getByText('Copy notes.txt')).toBeTruthy();
  expect(pcs.girni.of('files.upload')).toEqual([]);
}, 30_000);

it('asks for the folder when the other half has locked since it showed one', async () => {
  const pcs = await openApp(['girni', 'files']);
  pcs.mercy.more['files.download'] = () => ({ url: '/dl/D0', name: 'x', id: 'd' });
  vi.stubGlobal('fetch', vi.fn(async (address: string) => Response.json({ id: new URL(address).searchParams.get('copy') })));
  const halves = () => [...document.querySelectorAll('header h1')].map((name) => within(name.closest('header')!.parentElement!));
  await waitFor(() => expect(halves()).toHaveLength(2), { timeout: 5000 });
  fireEvent.click(await halves()[0].findByLabelText('photos, folder'));
  await waitFor(() => expect(Boolean(halves()[0].queryByLabelText('photos, folder'))).toBe(false));
  await settle(async () => pcs.links.mercy.set({ unlocked: false, state: 'locked' }));
  fireEvent.click(await screen.findByLabelText('Select notes.txt'));
  fireEvent.click(await screen.findByText('Copy to mercy'));
  await screen.findByRole('dialog');
  expect(sheet().getByText('Copy notes.txt')).toBeTruthy();
  expect(pcs.mercy.of('files.upload')).toEqual([]);
}, 30_000);

import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { replace } from '../state/nav.ts';
import { renderApp, typePin } from '../testing.tsx';
import type { LiveChange } from '../types/wire.ts';

beforeEach(() => { vi.useFakeTimers(); vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180); });
afterEach(() => { replace([]); vi.useRealTimers(); vi.restoreAllMocks(); });

const pass = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const restart = (): LiveChange =>
  ({ id: 'c1', kind: 'count', what: 'Restart', net: false, seconds_left: 600, state: 'pending', undo_act: 'power.cancel', endsAt: Date.now() + 600_000 });

test('a restart that is counting down stays on view, with Cancel, in a browser that was locked', async () => {
  const { links } = renderApp([]);
  await act(async () => links.mercy.set({ changes: [restart()] }));
  // Locking in a browser: the PC says nothing more of it (net/calls.ts).
  await act(async () => links.mercy.set({ unlocked: false, changes: [] }));
  const line = screen.getByRole('status');
  expect(line.textContent).toMatch(/^mercy restarts at \d\d:\d\d$/);
  await pass(545_000);
  expect(line.textContent).toBe('Restarting mercy in 55 s');
  await pass(60_000);
  expect(screen.queryByText(/Restarting|restarts/)).toBeNull();
});

test('its Cancel asks for the unlock and takes the restart back', async () => {
  const { links } = renderApp([]);
  await act(async () => links.mercy.set({ changes: [restart()] }));
  await act(async () => links.mercy.set({ unlocked: false, changes: [] }));
  vi.useRealTimers();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Cancel' })); });
  await typePin();
  await waitFor(() => expect(links.mercy.ran.map(({ id }) => id)).toContain('power.cancel'));
});

test('what the PC says after an unlock holds: a restart that was taken back is gone', async () => {
  const { links } = renderApp([]);
  await act(async () => links.mercy.set({ changes: [restart()] }));
  await act(async () => links.mercy.set({ unlocked: false, changes: [] }));
  await act(async () => links.mercy.set({ unlocked: true }));
  expect(screen.queryByText(/restarts/)).toBeNull();
  await act(async () => links.mercy.set({ unlocked: false }));
  expect(screen.queryByText(/restarts/)).toBeNull();
});

test('the strip about a silent PC does not come between the press and the release, which would move what is pressed', async () => {
  const { links } = renderApp(['mercy', 'settings', 'paired']);
  await act(async () => links.mercy.set({ state: 'offline', offlineSince: Date.now() }));
  await pass(1000);
  await act(async () => { fireEvent.pointerDown(document.body); });
  await pass(2000);
  expect(screen.queryByText('Reconnecting…')).toBeNull();
  await act(async () => { fireEvent.pointerUp(document.body); });
  await pass(1);
  expect(screen.getByText('Reconnecting…')).toBeTruthy();
});

test('"Lock both" ends in one line that names both PCs', async () => {
  const { links } = renderApp([]);
  await act(async () => { fireEvent.click(within(screen.getByRole('contentinfo')).getByRole('button', { name: /Lock mercy and girni now$/ })); });
  await pass(0);
  for (const link of [links.mercy, links.girni]) expect(link.ran.map(({ id }) => id)).toContain('auth.lock');
  expect(screen.getByText('mercy and girni are locked.')).toBeTruthy();
  expect(screen.queryByText('Locked.')).toBeNull();
});

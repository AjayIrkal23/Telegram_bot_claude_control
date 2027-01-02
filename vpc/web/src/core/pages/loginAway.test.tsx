/** "Web login" on This app inside Telegram, while the PC that holds it does not answer. */
import { act, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';

vi.mock('../telegram/telegram.ts', async (real) => ({ ...await real(), inTelegram: true }));
afterEach(() => replace([]));

const stands = { set: true, user: 'ajay', since: null, control: 'phone', hold: false, key: 'k', shows: [], trusts: null, off: false, closed_until: null, belongs_to: null };

test('while the PC does not answer no key of its web login can be pressed', async () => {
  const { link } = renderApp(['mercy', 'settings', 'app'], { act: (id) => (id === 'vpc.login.get' ? stands : true) });
  await waitFor(() => expect(screen.getByText('Name ajay')).toBeTruthy());
  const keys = () => ['New password', 'Show girni', /^Switch off/].map((name) => screen.getByRole('button', { name }).matches(':disabled'));
  expect(keys()).toEqual([false, false, false]);
  await act(async () => link.set({ state: 'offline' }));
  expect(keys()).toEqual([true, true, true]);
});

test('opened when the PC was gone already, its ways out can still be pressed', async () => {
  const { link } = renderApp(['mercy', 'settings'], { act: (id) => { if (id === 'vpc.login.get') throw new VpcError('offline', 'mercy does not answer.'); return true; } });
  await act(async () => { link.set({ state: 'offline' }); replace(['mercy', 'settings', 'app']); });
  expect((await screen.findByRole('button', { name: 'Try again' })).matches(':disabled')).toBe(false);
});

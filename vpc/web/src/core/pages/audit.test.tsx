import { act, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';

const row = (seq: number, unit: string) => ({ seq, ts: 1_900_000_000 + seq, device: 'a', label: 'Ajay\'s phone', ev: 'act', detail: { act: 'svc.system', args: { unit, op: 'stop' } } });
const answer = (id: string) => (id === 'vpc.audit' ? { more: false, rows: [row(1, 'cron.service')] } : true);
const asked = (link: { ran: { id: string }[] }) => link.ran.filter(({ id }) => id === 'vpc.audit').length;

beforeEach(() => { vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1440); });
afterEach(() => { replace([]); vi.restoreAllMocks(); });

test('the page Activity asks for the unlock before it reads the log, and forgets the log when the PC locks', async () => {
  const { link } = renderApp(['mercy', 'settings', 'activity'], { act: answer, unlocked: false });
  expect(await screen.findByRole('heading', { name: 'Unlock mercy' })).toBeTruthy();
  expect(screen.getByText('mercy is locked.')).toBeTruthy();
  expect(asked(link)).toBe(0);
  await act(async () => { link.set({ unlocked: true }); });
  expect(await screen.findByText(/cron\.service/)).toBeTruthy();
  expect(asked(link)).toBe(1);
  await act(async () => { link.set({ unlocked: false }); });
  expect(screen.queryByText(/cron\.service/)).toBeNull();
  expect(screen.getByText('mercy is locked.')).toBeTruthy();
});

test('on Home a locked PC says one word in the list, and the other one its log', async () => {
  const { links } = renderApp([], { act: answer, unlocked: false });
  const list = () => within(screen.getByRole('region', { name: 'Activity' }));
  expect(list().getAllByRole('listitem').map((one) => one.textContent)).toEqual(['mercyLocked', 'girniLocked']);
  expect([asked(links.mercy), asked(links.girni)]).toEqual([0, 0]);
  await act(async () => { links.girni.set({ unlocked: true }); });
  await waitFor(() => expect(list().getAllByRole('button')).toHaveLength(1));
  expect(list().getAllByText('Locked')).toHaveLength(1);
  expect([asked(links.mercy), asked(links.girni)]).toEqual([0, 1]);
  await act(async () => { links.girni.set({ state: 'offline' }); });
  expect(list().getAllByText('Locked')).toHaveLength(1);
});

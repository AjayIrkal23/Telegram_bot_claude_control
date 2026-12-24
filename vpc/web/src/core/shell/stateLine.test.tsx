import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { useTopic } from '../state/hooks.ts';
import { currentPath, replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import { topics } from '../testing/fixtures.ts';
import type { AreaDef } from '../types/area.ts';
import type { LinkState } from '../types/link.ts';
import { locksOf } from './StateLine.tsx';

const NOW = 1_900_000_000_000;
const pc = (name: string, minutes: number | null, state = 'ready') => ({ name, state: { state, unlocked: minutes !== null, unlockedUntil: minutes && NOW / 1000 + minutes * 60 } as unknown as LinkState });
function Overview() {
  useTopic('live');
  return <p>switches</p>;
}
const areas = [{ id: 'overview', tab: 'overview', title: 'Overview', icon: () => null, order: 10, Page: Overview }] as unknown as AreaDef[];

beforeEach(() => { vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180); });
afterEach(() => { replace([]); vi.restoreAllMocks(); });

test('how long the PCs stay unlocked is said once when it is the same, else for each by its name', () => {
  const says = (...pcs: ReturnType<typeof pc>[]) => locksOf(pcs, NOW).map((one) => one.says);
  expect(says(pc('mercy', 27), pc('girni', 27))).toEqual(['Locks in 27 min']);
  expect(locksOf([pc('mercy', 27), pc('girni', 27)], NOW)[0].pcs).toEqual(['mercy', 'girni']);
  expect(says(pc('mercy', 27), pc('girni', 4))).toEqual(['mercy locks in 27 min', 'girni locks in 4 min']);
  expect(says(pc('mercy', 27), pc('girni', null, 'locked'))).toEqual(['mercy locks in 27 min', 'girni is locked']);
  // Then the sentence without a name would speak for a PC of which nothing is known.
  expect(says(pc('mercy', 27), pc('girni', null, 'offline'))).toEqual(['mercy locks in 27 min']);
  expect(says(pc('girni', 0.2))).toEqual(['Locks in 1 min']);
  expect(says(pc('girni', -3))).toEqual(['girni is unlocked']);
});

test('the line at the top leads to every PC and part, and the time below locks at once', async () => {
  const { links } = renderApp([], { areas });
  const top = screen.getByRole('banner');
  await act(async () => { fireEvent.click(within(top).getByRole('button', { name: 'girni' })); });
  expect(currentPath()).toEqual(['girni', 'overview']);
  expect(within(top).getByRole('button', { name: 'Overview' }).getAttribute('aria-current')).toBe('page');
  await act(async () => links.girni.set({ unlockedUntil: Date.now() / 1000 + 600 }));
  await act(async () => { fireEvent.click(within(screen.getByRole('contentinfo')).getByRole('button', { name: /^Locks in \d+ min\. Lock girni now$/ })); });
  await waitFor(() => expect(links.girni.ran.map(({ id }) => id)).toContain('auth.lock'));
  expect(links.mercy.ran.map(({ id }) => id)).not.toContain('auth.lock');
});

test('the overview of a PC that does not answer shows what it said last and nothing that can be switched', async () => {
  const { links } = renderApp(['girni', 'overview'], { areas, topics: topics(false) });
  expect(screen.getByText('switches')).toBeTruthy();
  await act(async () => { links.girni.tell('live', new VpcError('offline', '')); links.girni.set({ state: 'offline', lastSeen: Date.now() }); });
  expect(screen.getByRole('heading', { name: 'girni does not answer' })).toBeTruthy();
  expect(screen.getByRole('heading', { name: /^Load at \d\d:\d\d$/ })).toBeTruthy();
  expect(screen.queryByText('switches')).toBeNull();
  await act(async () => links.girni.set({ state: 'ready' }));
  expect(screen.getByText('switches')).toBeTruthy();
});

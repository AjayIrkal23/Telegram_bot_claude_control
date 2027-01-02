import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { useTopic } from '../state/hooks.ts';
import { currentPath, replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import { topics } from '../testing/fixtures.ts';
import type { AreaDef } from '../types/area.ts';
import type { LinkState } from '../types/link.ts';
import { newBuild } from './newBuild.ts';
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

test('the line at the foot says of a silent PC what its page says: one time, and why', async () => {
  const { links } = renderApp(['girni', 'overview'], { areas });
  const foot = () => screen.getAllByRole('contentinfo')[0]!.textContent;       // the second is the end of the sheet about the new version
  const page = () => screen.getByRole('main').textContent;
  // Off already when the app was opened: the page heard of it an hour ago, and found out just now that it does not answer.
  const seen = new Date();
  seen.setHours(0, 1, 0, 0);
  await act(async () => { links.girni.set({ state: 'offline', lastSeen: seen.getTime(), offlineSince: seen.getTime() + 86_000_000 }); });
  expect(foot()).toContain('girni does not answer since 00:01');
  expect(page()).toContain('Last seen at 00:01.');
  // Yesterday is not today.
  await act(async () => { links.girni.set({ lastSeen: new Date(2026, 0, 3, 14, 5).getTime() }); });
  expect(foot()).toMatch(/girni does not answer since 3 Jan.*, 14:05/);
  expect(page()).toMatch(/Last seen 3 Jan.*, 14:05\./);
  await act(async () => { links.girni.set({ changes: [{ id: 'c', kind: 'timed', what: 'Wi-Fi off', net: true, state: 'pending', endsAt: Date.now() + 60_000 }] as never }); });
  expect(foot()).toContain('girni is offline on purpose');
  expect(foot()).not.toContain('does not answer');
  await act(async () => { links.girni.set({ changes: [], outdated: 'pc' }); });
  expect(foot()).toContain('girni and this page do not fit');
  expect(page()).toContain('girni and this page do not fit');
  await act(async () => { links.girni.set({ outdated: 'app' }); newBuild.set({ build: '2099-01-01.1', what: [] }); });
  expect(foot()).toContain('This page is too old for girni');
  expect(page()).toContain('This page is too old for girni.');
  await act(async () => { newBuild.set(null); });
});

test('the overview of a PC that does not answer shows what it said last and nothing that can be switched', async () => {
  const { links } = renderApp(['girni', 'overview'], { areas, topics: topics(true) });          // the one with graphics
  expect(screen.getByText('switches')).toBeTruthy();
  await act(async () => { links.girni.tell('live', new VpcError('offline', '')); links.girni.set({ state: 'offline', lastSeen: Date.now() }); });
  expect(screen.getByRole('heading', { name: 'girni does not answer' })).toBeTruthy();
  const last = screen.getByRole('heading', { name: /^Load at \d\d:\d\d$/ }).parentElement!;
  // Graphics stands where it stands on the overview of a PC that answers, not at the end.
  expect([...last.querySelectorAll('[data-cut]')].map((one) => one.textContent).slice(0, 4)).toEqual(['CPU', 'Memory', 'Graphics', 'Temperature']);
  expect(screen.queryByText('switches')).toBeNull();
  await act(async () => links.girni.set({ state: 'ready' }));
  expect(screen.getByText('switches')).toBeTruthy();
});

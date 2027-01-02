import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { DESK } from './testing/fakes.ts';
import { button, open, pageState, says, usePage } from './testing/page.tsx';

/** All monitors at once: what stops all of them is said once, with its one next step. */
vi.mock('./picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
afterEach(() => { vi.useRealTimers(); });

const sessions = (locked: boolean) => ({ rows: [{ locked }] });

/** From the single picture to all of them; none has come yet. */
async function open3() {
  const view = await open({ topics: { monitors: { rows: DESK }, sessions: sessions(true) } });
  fireEvent.click(await button(/Choose another monitor/));
  fireEvent.click(await button('All'));
  await waitFor(() => expect(pageState.sockets).toHaveLength(4));
  await waitFor(() => expect(pageState.sockets[3].readyState).toBe(1));
  return view;
}
async function all() {
  const view = await open3();
  await act(async () => pageState.sockets.slice(1).forEach((socket) => socket.say({ t: 'closed', reason: 'locked' })));
  return view;
}

test('when no picture comes it says so after 10 s, once, and one tap on "Try again" asks for every monitor again', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  await open3();
  expect(screen.getAllByText('Connecting…')).toHaveLength(1);
  await act(() => vi.advanceTimersByTimeAsync(10_100));
  expect(screen.getByText('mercy has not answered.')).toBeTruthy();
  fireEvent.click(await button('Try again'));
  await waitFor(() => expect(pageState.sockets).toHaveLength(7));
});

test('one picture is enough: the others say for themselves that they are still on their way', async () => {
  await open3();
  await act(async () => { pageState.sockets[2].picture(1); });
  await waitFor(() => expect(screen.getAllByText('Connecting…')).toHaveLength(2));
});

test('a locked desktop is said once, and one tap on Unlock is for every monitor', async () => {
  await all();
  expect(screen.getByText('mercy\'s desktop is locked.')).toBeTruthy();
  expect(screen.getAllByRole('button', { name: 'Unlock mercy\'s desktop' })).toHaveLength(1);
});

test('unlocked at the PC, every picture comes back by itself', async () => {
  const { link } = await all();
  await says('mercy\'s desktop is locked.');
  await act(async () => link.tell('sessions', sessions(false)));
  await waitFor(() => expect(pageState.sockets).toHaveLength(7));
  expect(DESK.map(({ name }) => screen.getByRole('button', { name: `Open ${name}` }))).toHaveLength(3);
});

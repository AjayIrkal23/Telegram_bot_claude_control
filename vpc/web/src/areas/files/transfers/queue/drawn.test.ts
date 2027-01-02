import { act, renderHook } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { file } from '../testing/disk.ts';
import { ids, items, send, withQueue } from '../testing/queue.ts';
import { getBatch, setItem, setSent, useQueue } from './store.ts';

withQueue();

/** Shows the queue, and says how often it was drawn while `work` ran. */
async function drawn(count: number, work: (all: number[]) => void) {
  send(Array.from({ length: count }, (_, i) => file(`f${i}`, 1)), { pc: 'girni' });
  expect(getBatch(items()[0].batch)?.state).toBe('asks');                     // nothing of it moves by itself before the PC has said that there is room
  let times = 0;
  const { result, unmount } = renderHook(() => { times += 1; return useQueue(); });
  await act(async () => { vi.advanceTimersByTime(1000); });
  times = 0;
  for (const id of ids()) act(() => work([id]));
  return { times: () => times, sent: () => result.current.items.filter(({ sent }) => sent === 1).length, unmount };
}

it('draws a short queue at each change', async () => {
  const seen = await drawn(20, ([id]) => setItem(id, { sent: 1 }));
  expect([seen.times(), seen.sent()]).toEqual([20, 20]);
  seen.unmount();
});

it('draws a long one a few times a second, and the last state of it too', async () => {
  const seen = await drawn(1000, ([id]) => setItem(id, { sent: 1 }));
  expect(seen.times()).toBe(0);
  act(() => { vi.advanceTimersByTime(250); });
  expect([seen.times(), seen.sent()]).toEqual([1, 1000]);
  act(() => { setItem(ids()[0], { state: 'runs' }); setSent(ids()[0], 0); vi.advanceTimersByTime(500); });
  expect(seen.sent()).toBe(999);
  seen.unmount();
});

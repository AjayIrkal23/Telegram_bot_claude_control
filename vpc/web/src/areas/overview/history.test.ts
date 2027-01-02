import { renderHook } from '@testing-library/react';
import { useSyncExternalStore } from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import type { Live } from '../system/types.ts';
import { minuteOf, noteLive, useCourse, useMinute } from './history.ts';

const reading = (pct: number) => ({ cpu: { pct } }) as Live;
const seen = (pc: string, now: number) => minuteOf(pc, now).map(({ cpu }) => cpu.pct);

describe('the last minute', () => {
  it('has one value for a second, and a second without a reading keeps the one before', () => {
    noteLive('a', reading(1), 1_000_000);
    noteLive('a', reading(2), 1_000_990);
    noteLive('a', reading(3), 1_004_010);
    expect(seen('a', 1_004_100)).toEqual([1, 2, 2, 2, 3]);
  });

  it('stays true to the clock when every reading comes late', () => {
    for (let i = 0; i <= 20; i += 1) noteLive('b', reading(i), 2_000_000 + i * 1400);
    expect(seen('b', 2_028_000)).toHaveLength(29);
  });

  it('holds sixty of them', () => {
    for (let i = 0; i < 80; i += 1) noteLive('c', reading(i), 3_000_000 + i * 1000);
    expect(seen('c', 3_079_000)).toEqual(Array.from({ length: 60 }, (_, i) => i + 20));
  });

  it('begins anew after a gap, and says nothing when the last reading is old', () => {
    noteLive('d', reading(1), 4_000_000);
    expect(seen('d', 4_300_000)).toEqual([]);
    noteLive('d', reading(9), 4_300_000);
    expect(seen('d', 4_300_000)).toEqual([9]);
  });

  it('sees a break also after many readings that came at once', () => {
    for (let i = 0; i < 30; i += 1) noteLive('f', reading(i), 6_000_000);
    noteLive('f', reading(77), 6_012_000);
    expect(seen('f', 6_012_000)).toEqual([77]);
  });

  it('counts a reading once, also when the next page shows it again', () => {
    const one = reading(5);
    noteLive('e', one, 5_000_000);
    noteLive('e', one, 5_001_000);
    expect(seen('e', 5_001_000)).toEqual([5]);
  });
});

describe('the pages that draw it', () => {
  const react = globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean };
  afterEach(() => { react.IS_REACT_ACT_ENVIRONMENT = true; });

  it('take sixty readings that come in one go, as when a phone wakes', async () => {
    let now = reading(0);
    const listeners = new Set<() => void>();
    const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
    const view = renderHook(() => {
      const data = useSyncExternalStore(subscribe, () => now);                 // as the values of a topic reach a page
      return { minute: useMinute('g', data, false), course: useCourse('g', data, false) };
    });
    react.IS_REACT_ACT_ENVIRONMENT = false;                                    // React as in a browser: each message is drawn by itself
    for (let i = 1; i <= 60; i += 1) {
      now = reading(i);
      listeners.forEach((listener) => listener());
      await new Promise<void>((done) => { queueMicrotask(done); });
    }
    await new Promise((done) => { setTimeout(done, 50); });
    expect(view.result.current.minute.at(-1)!.cpu.pct).toBe(60);
    expect(view.result.current.course.length).toBeGreaterThan(0);
  });
});

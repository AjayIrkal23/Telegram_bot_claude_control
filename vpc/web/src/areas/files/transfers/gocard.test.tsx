import { screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { renderArea } from '../../../core/testing.tsx';
import { BatchCard } from './GoCard.tsx';
import { ROOT_AHEAD } from './queue/ahead.ts';
import type { Batch, Item } from './types.ts';

test('a go as root of more files than can have an address says how many go on when the PC locks itself', () => {
  const dir = { path: '/etc' };
  const batch: Batch = { id: 1, pc: 'mercy', dir, root: true, state: 'open', note: '', left: [] };
  const items = Array.from({ length: ROOT_AHEAD + 10 }, (_, i): Item => ({
    id: i + 1, batch: 1, pc: 'mercy', root: true, file: new File([], `f${i}`), size: 10, mtime: 0, dir, name: `f${i}`, replace: false, state: 'waits', sent: 0, error: '',
    ...(i < ROOT_AHEAD ? { address: '/up', start: 0 } : {}),
  }));
  renderArea(<BatchCard batch={batch} items={items} />);
  expect(screen.getByText(`When mercy locks itself, ${ROOT_AHEAD} of ${ROOT_AHEAD + 10} go on, the rest after the unlock`)).toBeTruthy();
});

test('a file that he stopped is not counted among the further files of the go', () => {
  const dir = { path: '/home/mercy' };
  const batch: Batch = { id: 1, pc: 'mercy', dir, root: false, state: 'open', note: '', left: [] };
  const item = (id: number, state: Item['state']): Item => ({
    id, batch: 1, pc: 'mercy', root: false, file: new File([], `f${id}`), size: 10, mtime: 0, dir, name: `f${id}`, replace: false, state, sent: 0, error: '',
  });
  renderArea(<BatchCard batch={batch} items={[item(1, 'stopped'), item(2, 'paused')]} />);
  expect(screen.queryByText(/more/)).toBeNull();
});

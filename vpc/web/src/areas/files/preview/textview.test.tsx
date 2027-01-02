import { act as settle, fireEvent, screen } from '@testing-library/react';
import { useImperativeHandle, type Ref } from 'react';
import { expect, it, vi } from 'vitest';
import { renderArea } from '../../../core/testing.tsx';
import { TextView } from './TextView.tsx';

const show = vi.hoisted(() => vi.fn());
vi.mock('../../terminal/history/Lines.tsx', () => ({
  Lines: ({ ref }: { ref: Ref<unknown> }) => { useImperativeHandle(ref, () => ({ show, end: () => {} })); return null; },
}));

it('brings a hit into view up to where it ends', async () => {
  const item = { name: 'a.log', type: 'file' as const, size: 14, mtime: 0, ref: { path: '/home/mercy/a.log' } };
  await settle(async () => { renderArea(<TextView item={item} root={false} first={{ text: 'a\nlong line here', size: 14, binary: false }} />); });
  await settle(async () => { fireEvent.change(screen.getByPlaceholderText('Find in this text'), { target: { value: 'here' } }); });
  expect(show).toHaveBeenLastCalledWith(1, 10, 14);
});

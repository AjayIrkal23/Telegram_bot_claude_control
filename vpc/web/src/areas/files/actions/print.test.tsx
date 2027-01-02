import { act as settle, fireEvent, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { toasts } from '../../../core/state/overlays.ts';
import { renderArea } from '../../../core/testing.tsx';
import type { Item } from '../types/files.ts';
import { PrintSheet } from './PrintSheet.tsx';

const item: Item = { name: 'report.pdf', type: 'file', size: 100, mtime: 1_766_000_000, ref: { path: '/home/mercy/report.pdf' } };
const printers = { rows: [{ name: 'Home', state: 'idle', reason: 'none', default: true, jobs: [] }] };
const said = () => toasts.get().map(({ text }) => text);
const print = async (answer: () => unknown) => {
  const onClose = vi.fn();
  renderArea(<PrintSheet item={item} onClose={onClose} />, { caps: { printing: true }, topics: { printers }, act: answer });
  await settle(async () => { fireEvent.click(screen.getByRole('button', { name: /^Home/ })); });
  return onClose;
};

it('says once where the file went', async () => {
  const onClose = await print(() => ({}));
  expect(said()).toEqual(['report.pdf is with Home.']);
  expect(onClose).toHaveBeenCalled();
});

it('says why it did not print, and stays open', async () => {
  const onClose = await print(() => { throw new VpcError('failed', 'The printer is offline.'); });
  expect(said()).toEqual(['The printer is offline.']);
  expect(onClose).not.toHaveBeenCalled();
});

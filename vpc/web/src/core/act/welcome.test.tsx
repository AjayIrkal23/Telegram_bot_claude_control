import { act, fireEvent, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { renderArea } from '../testing.tsx';
import { welcome } from './Welcome.tsx';

test('a name typed for a new browser counts on "Go on", without a second button', async () => {
  const { link } = renderArea(<div />);
  let over!: Promise<void>;
  act(() => { over = welcome(link, false); });
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: '  Kitchen laptop ' } });
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Go on' })); await over; });
  expect(link.ran.map(({ id, args }) => ({ id, args }))).toEqual([{ id: 'vpc.devices.rename', args: { device: 'test', label: 'Kitchen laptop' } }]);
});

test('closing the question renames nothing', async () => {
  const { link } = renderArea(<div />);
  let over!: Promise<void>;
  act(() => { over = welcome(link, false); });
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Kitchen laptop' } });
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Close' })); await over; });
  expect(link.ran).toEqual([]);
});

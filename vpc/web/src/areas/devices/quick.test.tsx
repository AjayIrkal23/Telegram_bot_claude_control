import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { QuickGrid } from '../../core/index.ts';
import { VpcError } from '../../core/net/error.ts';
import { currentPath } from '../../core/state/nav.ts';
import { renderArea } from '../../core/testing.tsx';
import areas from './index.tsx';

describe('a switch whose state was not read', () => {
  it('shows a dash on a locked PC, not a bar that never ends', async () => {
    renderArea(<QuickGrid where="overview" />, { areas, unlocked: false, topics: {} });
    expect(await screen.findByRole('button', { name: 'Sound—' })).toBeTruthy();
  });

  it('shows a dash when the PC cannot read it, as a server without sound', async () => {
    const failed = new VpcError('not_supported', 'This PC has no sound system.');
    renderArea(<QuickGrid where="overview" />, { areas, topics: { sound: failed } });
    expect(await screen.findByRole('button', { name: 'Sound—' })).toBeTruthy();
  });

  it('is no switch yet: drawn off, it would say that Bluetooth and the sound are off', async () => {
    renderArea(<QuickGrid where="overview" />, { areas, topics: {} });
    const [bluetooth, sound] = [await screen.findByRole('button', { name: 'Bluetooth' }), screen.getByRole('button', { name: 'Sound' })] as HTMLButtonElement[];
    for (const row of [bluetooth, sound]) {
      expect(row.hasAttribute('aria-pressed')).toBe(false);
      expect(row.disabled).toBe(false);
    }
    expect(screen.queryByRole('slider')).toBeNull();
  });
});

it('without an output the row Sound says so, is not disabled, and opens the page that says why', async () => {
  renderArea(<QuickGrid where="overview" />, { areas, topics: { sound: { server: 'x', overamp: false, sinks: [], sources: [], streams: [], cards: [] } } });
  const row = await screen.findByRole<HTMLButtonElement>('button', { name: 'SoundNo output' });
  expect(row.disabled).toBe(false);
  fireEvent.click(row);
  expect(currentPath()).toEqual(['mercy', 'settings', 'sound']);
});

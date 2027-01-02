import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { QuickGrid } from '../../core/index.ts';
import { VpcError } from '../../core/net/error.ts';
import { renderArea } from '../../core/testing.tsx';
import area from './index.tsx';

describe('the quick switch of Claude, when the number of sessions was not read', () => {
  it('shows a dash on a locked PC, not a bar that never ends', async () => {
    renderArea(<QuickGrid where="overview" />, { areas: [area], unlocked: false, topics: {} });
    expect(await screen.findByRole('button', { name: 'Claude—' })).toBeTruthy();
  });

  it('shows a dash when the PC cannot read it', async () => {
    renderArea(<QuickGrid where="overview" />, { areas: [area], topics: { slow: new VpcError('failed', 'tmux does not answer') } });
    expect(await screen.findByRole('button', { name: 'Claude—' })).toBeTruthy();
  });

  it('still shows the number that a locked phone may read', async () => {
    renderArea(<QuickGrid where="overview" />, { areas: [area], unlocked: false, topics: { slow: { claude_sessions: 2 } } });
    expect(await screen.findByRole('button', { name: 'Claude2 running' })).toBeTruthy();
  });
});

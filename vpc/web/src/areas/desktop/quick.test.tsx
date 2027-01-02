import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { QuickGrid } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { DISPLAYS } from './fixtures.ts';
import areas from './index.tsx';

describe('the quick switches of the desktop', () => {
  it('are not there on a PC without a desktop', async () => {
    renderArea(<QuickGrid where="overview" />, { areas, caps: { gnome: false }, topics: { displays: DISPLAYS } });
    await screen.findByRole('group', { name: 'Quick switches' });
    expect(screen.queryByRole('button', { name: /Night light|Do not disturb/ })).toBeNull();
  });

  it('show a dash on a locked PC, not a bar that never ends', async () => {
    renderArea(<QuickGrid where="overview" />, { areas, unlocked: false, topics: {} });
    expect(await screen.findByRole('button', { name: 'Night light—' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Do not disturb—' })).toBeTruthy();
  });
});

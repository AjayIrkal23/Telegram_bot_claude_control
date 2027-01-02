import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { PrintersPage } from './PrintersPage.tsx';

const queue = { name: 'HP', state: 'idle', reason: '', default: true, jobs: [] };

describe('a PC without a print service (contracts 29, line 5.1)', () => {
  it('says so in one sentence and offers nothing that it would refuse', async () => {
    renderArea(<PrintersPage />, { pc: 'girni', caps: { printing: false }, topics: { printers: { rows: [queue] } } });
    expect(await screen.findByText('girni has no print service.')).toBeTruthy();
    expect(screen.queryByRole('button')).toBeNull();
  });
});

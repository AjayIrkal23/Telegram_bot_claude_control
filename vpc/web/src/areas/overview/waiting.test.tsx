// While the PC is still being asked, no figure says something as if it were known; old values are greyed below a button in full ink.
import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { live } from '../../core/testing/fixtures.ts';
import { renderArea } from '../../core/testing.tsx';
import system from '../system/index.tsx';
import { Chart } from './Chart.tsx';
import overview from './index.tsx';

vi.mock('uplot', () => ({ default: class { setData() {} setSize() {} setCursor() {} destroy() {} } }));
afterEach(cleanup);

const show = (topics: Record<string, unknown>, rest: string[] = []) => renderArea(<overview.Page rest={rest} />, { topics, areas: [overview, ...system] });
const tile = (name: RegExp) => screen.getByRole('button', { name }).textContent;

describe('the figures', () => {
  it('wait while the PC is asked, and say "—" only of what will not come', async () => {
    const { link } = show({});
    await screen.findByRole('button', { name: /^Memory/ });
    expect([tile(/^Memory/), tile(/^Disk/)]).toEqual(['Memory', 'Disk']);
    await act(async () => link.set({ state: 'offline' }));
    expect([tile(/^Memory/), tile(/^Disk/)]).toEqual(['Memory—', 'Disk—']);
  });

  it.each(['cpu', 'memory', 'gpu', 'disks'])('%s keeps "Try again" in full ink above its old values', async (name) => {
    const slow = { disks: [], temps: [], fans: [], smart: [], claude_sessions: 0 };
    const { link } = show({ live: live(false), slow, procs: { total: 0, rows: [] } }, [name]);
    await act(async () => {});
    await act(async () => link.tell(name === 'disks' ? 'slow' : 'live', new VpcError('failed', 'Something went wrong on mercy.')));
    const again = screen.getByRole('button', { name: 'Try again' });
    expect(again.closest('[data-stale]')).toBeNull();
    expect(document.querySelector('[data-stale]')).not.toBeNull();
  });

  it.each([[[]], [[47]]])('say why a course of old values with no line is empty: %j', (values) => {
    const { container } = render(<Chart values={values} known={47} label="CPU" old />);
    expect(container.textContent).toBe('47 %no new readings');
  });
});

describe('a PC that does not answer', () => {
  it('has "Try now" beside its sentence', async () => {
    const { link } = show({ live: live(false), procs: { total: 0, rows: [] } }, ['cpu']);
    await act(async () => {});
    await act(async () => link.set({ state: 'offline' }));
    expect(screen.getByRole('button', { name: 'Try now' }).parentElement!.className).toContain('beside');
  });
});

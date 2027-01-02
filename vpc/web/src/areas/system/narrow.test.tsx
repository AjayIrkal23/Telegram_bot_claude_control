import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import cases from './fits.cases.json';
import { lineFits, programFits, programsThatFit, serviceFits } from './fits.ts';
import { LogsPage } from './LogsPage.tsx';
import { ProcessesPage } from './ProcessesPage.tsx';
import { ServicesPage } from './ServicesPage.tsx';
import { Trouble } from './Trouble.tsx';
import type { ProcRow, ServiceRow } from './types.ts';

const proc = (name: string, pid: number, ppid = 1): ProcRow => ({ pid, ppid, start: 5000, name, user: 'ajay', cpu: 8, rss: 1024, nice: 0, unit: '', own: true });
const service = (unit: string, active: string): ServiceRow => ({ unit, desc: '', active, sub: active, enabled: 'enabled', mem: 1 });
const line = (msg: string, t = 1_790_000_000) => ({ t, prio: 6, unit: 'ssh.service', msg });
const type = (text: string) => fireEvent.change(screen.getByRole('searchbox'), { target: { value: text } });
const click = async (name: string) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const units = () => screen.getAllByRole('listitem').map((row) => row.querySelector('span span')!.textContent);

describe('the page narrows a list by the rule of the PC (vpc/tests/test_system_fits.py reads the same cases)', () => {
  it.each(cases.programs)('programs: $q', ({ q, row, fits }) => expect(programFits(row as unknown as ProcRow, q)).toBe(fits));
  it.each(cases.services)('services: "$q", "$state"', ({ q, state, row, fits }) => expect(serviceFits(row as unknown as ServiceRow, q, state)).toBe(fits));

  it('a tree keeps whoever started a program that fits', () => {
    const rows = [proc('init', 1, 0), proc('shell', 5), proc('notes', 6, 5), proc('cron', 7)];
    expect(programsThatFit(rows, 'notes', true).map(({ name }) => name)).toEqual(['init', 'shell', 'notes']);
    expect(programsThatFit(rows, 'notes', false).map(({ name }) => name)).toEqual(['notes']);
  });

  it('a line that the PC cut off, or that it says itself, stays', () => {
    expect([lineFits(line('Timeout of eth0'), 'timeout'), lineFits(line('fine'), 'timeout')]).toEqual([true, false]);
    expect([lineFits(line('x'.repeat(2000)), 'timeout'), lineFits(line('Older lines could not be read.', 0), 'timeout')]).toEqual([true, true]);
  });
});

// In these tests every question gets the whole list, so whatever is narrowed was narrowed by the page.
describe('after a search or a choice the list holds only what fits', () => {
  it('programs: at once, and one line when nothing does', async () => {
    renderArea(<ProcessesPage rest={[]} />, { topics: { procs: { total: 2, rows: [proc('firefox', 100), proc('cron', 101)] } } });
    await screen.findByText('firefox');
    type('fire');
    expect(screen.queryByText('cron')).toBeNull();
    expect(screen.getByText('firefox')).toBeTruthy();
    type('notes');
    expect(screen.queryByText('firefox')).toBeNull();
    expect(screen.queryByText(/No program fits/)).toBeNull();          // the PC has not been asked yet, and it knows more programs
    expect(await screen.findByText('No program fits “notes”.', {}, { timeout: 2000 })).toBeTruthy();
    await click('Clear search');
    expect(await screen.findByText('cron')).toBeTruthy();
  });

  it('services: by name and by state', async () => {
    const rows = [service('apport.service', 'failed'), service('cron.service', 'active'), service('cups.service', 'inactive')];
    renderArea(<ServicesPage />, { topics: { services: { rows, failed: 1 } } });
    await screen.findByText('cron');
    await click('Filter');
    await click('Running');
    expect(units()).toEqual(['cron']);
    await click('Stopped');
    expect(units()).toEqual(['cups']);
    type('notes');
    expect(await screen.findByText('No service fits.', {}, { timeout: 2000 })).toBeTruthy();
  });

  it('services: Running holds only what runs, not what has done its work', async () => {
    const rows = [service('cron.service', 'active'), { ...service('setvtrgb.service', 'active'), sub: 'exited' }];
    renderArea(<ServicesPage />, { topics: { services: { rows, failed: 0 } } });
    await screen.findByText('setvtrgb');
    await click('Filter');
    await click('Running');
    expect(units()).toEqual(['cron']);
  });

  it('the services among which the lines of the journal are chosen, and the lines themselves', async () => {
    const services = { rows: [service('apport.service', 'failed'), service('cron.service', 'active')], failed: 1 };
    renderArea(<LogsPage rest={['user', 'pipewire.service']} />, { topics: { journal: { rows: [line('a timeout'), line('all is well')], skipped: 9, cursor: null }, services } });
    await screen.findByText(/all is well/);
    type('timeout');
    expect(screen.queryByText(/all is well/)).toBeNull();
    expect(screen.getByText(/a timeout/)).toBeTruthy();
    type('notes');
    expect(await screen.findByText('No line fits.', {}, { timeout: 2000 })).toBeTruthy();
    await click('Filters (1)');
    expect(screen.getByRole('button', { name: 'pipewire.service' }).getAttribute('aria-current')).toBe('true');      // the chosen one, though this list has none of the user's
    fireEvent.change(screen.getByPlaceholderText('Find a service'), { target: { value: 'cron' } });
    expect(screen.queryByRole('button', { name: 'apport.service' })).toBeNull();
    expect(screen.getByRole('button', { name: 'cron.service' })).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText('Find a service'), { target: { value: 'notes' } });
    expect(await screen.findByText('No service fits.', {}, { timeout: 2000 })).toBeTruthy();
  });
});

describe('a PC that has locked itself', () => {
  it('no longer shows the list of before, and its button opens the unlock sheet', async () => {
    const view = renderArea(<ProcessesPage rest={[]} />, { pc: 'girni', topics: { procs: { total: 1, rows: [proc('firefox', 100)] } } });
    await screen.findByText('firefox');
    // As core/net/topics.ts does it: the values of a locked PC go. Sorted anew, so that the page looks at this answer.
    const shut = { data: null, error: new VpcError('locked', 'girni is locked.'), stale: true, at: null };
    view.link.topic = () => ({ get: () => shut, subscribe: () => () => {} });
    await act(async () => view.link.set({ unlocked: false }));
    fireEvent.click(screen.getByRole('tab', { name: 'Memory' }));
    expect(screen.queryByText('firefox')).toBeNull();
    await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'Unlock girni' }).at(-1)!); });          // the first is the lock in the header
    expect(await screen.findByRole('dialog', { name: 'Unlock girni' })).toBeTruthy();
  });

  it('above a part of a page: the same sheet, and one more reading when it is open already', async () => {
    let asked = 0;
    const part = <Trouble error={new VpcError('locked', 'girni is locked.')} again={() => { asked += 1; }} />;
    const view = renderArea(part, { pc: 'girni', unlocked: false });
    await click('Unlock girni');
    expect(await screen.findByRole('dialog', { name: 'Unlock girni' })).toBeTruthy();
    expect(asked).toBe(0);
    await act(async () => view.link.set({ unlocked: true }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await click('Unlock girni');
    expect(asked).toBe(1);
  });
});

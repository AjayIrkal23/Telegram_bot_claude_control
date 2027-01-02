import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { LogsPage } from './LogsPage.tsx';
import { Pm2Tab } from './Pm2Tab.tsx';
import { ProcessesPage } from './ProcessesPage.tsx';
import { stateWord } from './ServiceList.tsx';
import { ServicesPage } from './ServicesPage.tsx';
import type { ProcRow } from './types.ts';

const proc: ProcRow = { pid: 100, ppid: 1, start: 5000, name: 'firefox', user: 'mercy', cpu: 8, rss: 1024, nice: 0, unit: '', own: true, cmd: '/usr/bin/firefox' };
const service = { unit: 'cron.service', desc: 'Regular jobs', active: 'active', sub: 'running', enabled: 'enabled', mem: 1 };
const click = async (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
/** The row of a sheet with this title, as one text. */
const row = (title: string) => screen.getByText(title).closest('[role="dialog"] div, dialog div')!.textContent;

describe('the sheet of a service', () => {
  const open = async (over: object) => {
    renderArea(<ServicesPage />, { topics: { services: { rows: [{ ...service, ...over }], failed: 0 } } });
    await click(/^cron/);
  };

  it.each([
    ['enabled', 'yes'], ['disabled', 'no'], ['static', 'only when needed'], ['indirect', 'only when needed'], ['masked', 'blocked'],
    ['masked-runtime', 'blocked until a restart'], ['', 'not set'], ['generated', 'generated'],
  ])('says for "%s" whether it starts with the PC: %s', async (enabled, words) => {
    await open({ enabled });
    expect(row('Starts with the PC')).toContain(words);
  });

  it('names the operations that a reason stands against', async () => {
    const [ends, hurts] = ['The app itself hangs on this.', 'Everybody is logged out.'];
    await open({ protect: { stop: ['refuse', ends], disable: ['refuse', ends], mask: ['refuse', ends], restart: ['danger', hurts] } });
    expect(row('Stop, Disable, Mask')).toContain(ends);
    expect(screen.getByRole('dialog').textContent).toContain(`Restart${hurts}`);
  });

  it('calls one that is on its way down stopping', () => {
    expect(stateWord({ active: 'deactivating', sub: 'stop-sigterm' })).toBe('stopping');
  });
});

describe('the sheet of a program', () => {
  const open = async (over: Partial<ProcRow>) => {
    renderArea(<ProcessesPage rest={[]} />, { topics: { procs: { total: 1, rows: [{ ...proc, ...over }] } } });
    await click(/firefox/);
  };

  it.each([[0, ''], [10, 'priority lowered by 10'], [-5, 'priority raised by 5']])('says what priority %i is', async (nice, words) => {
    await open({ nice });
    const text = screen.getByRole('dialog').textContent!;
    if (words) expect(text).toContain(words); else expect(text).not.toContain('priority lowered');
  });

  it.each([[0, 'started by the system itself'], [1, 'started by the system itself'], [77, 'started by number 77']])('says who started it: %i', async (ppid, words) => {
    await open({ ppid });
    expect(screen.getByRole('dialog').textContent).toContain(words);
  });

  it('offers no way round a refusal through its service', async () => {
    await open({ protect: ['refuse', 'The app itself hangs on this.'], service: { unit: 'vpc-agent.service', user: false } });
    expect(screen.getByText('The app itself hangs on this.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /instead/ })).toBeNull();
  });

  it('offers to stop the service of one that is only protected', async () => {
    await open({ protect: ['danger', 'Colleagues work with it.'], service: { unit: 'mongod.service', user: false } });
    expect(screen.getByRole('button', { name: 'Stop its service instead' })).toBeTruthy();
  });
});

describe('what stands in words', () => {
  it('counts one restart of a pm2 program as one', async () => {
    const program = { id: 0, name: 'worker', status: 'online', restarts: 1, cpu: 3, mem: 1024 };
    renderArea(<Pm2Tab />, { topics: { pm2: { rows: [program, { ...program, id: 1, restarts: 2 }] } } });
    expect(await screen.findByText('online, 1 restart')).toBeTruthy();
    expect(screen.getByText('online, 2 restarts')).toBeTruthy();
  });

  it('names what narrows the journal, also while he types', async () => {
    renderArea(<LogsPage rest={['ssh.service']} />, { topics: { journal: { rows: [], skipped: 0, cursor: null } } });
    fireEvent.change(await screen.findByRole('searchbox'), { target: { value: 'fail' } });
    expect(screen.getByText('Only ssh.service')).toBeTruthy();
    await click('Filters (1)');
    fireEvent.click(await screen.findByRole('tab', { name: 'The one before' }));
    expect(screen.getByText('Only ssh.service, the boot before')).toBeTruthy();
  });

  it('says nothing about filters while there are none', async () => {
    renderArea(<LogsPage rest={[]} />, { topics: { journal: { rows: [], skipped: 0, cursor: null } } });
    await screen.findByText('The journal is empty.');
    expect(screen.queryByText(/^Only/)).toBeNull();
  });
});

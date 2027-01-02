import { act, fireEvent, screen } from '@testing-library/react';
import { useState, type ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { LogsPage } from './LogsPage.tsx';
import { ProcessesPage } from './ProcessesPage.tsx';
import { ServicesPage } from './ServicesPage.tsx';
import { TimersTab } from './TimersTab.tsx';

type View = ReturnType<typeof renderArea>;
const proc = { pid: 100, ppid: 1, start: 5000, name: 'firefox', user: 'mercy', cpu: 8, rss: 1024, nice: 0, unit: '', own: true };
const cron = { unit: 'cron.service', desc: 'Regular jobs', active: 'active', sub: 'running', enabled: 'enabled', mem: 1 };
const timer = { timer: 'fstrim.timer', unit: 'fstrim.service', active: 'active', enabled: 'enabled', next: null as number | null, last: null };
const journal = { rows: [{ t: 1_790_000_000, prio: 6, unit: 'ssh.service', msg: 'hello' }], skipped: 0, cursor: null };

/** Keeps what the page asks for; the PC is still silent about what `silent` names. */
function listen(view: View, silent: (name: string, args: any) => boolean = () => false): [string, any][] {
  const asked: [string, any][] = [];
  const real = view.link.topic.bind(view.link);
  const state = { data: null, error: null, stale: true, at: null };
  view.link.topic = (name: string, args: any = {}) => {
    asked.push([name, args]);
    return silent(name, args) ? { get: () => state, subscribe: () => () => {} } : real(name, args);
  };
  return asked;
}
/** The core keeps a settings page when only what follows its name in the address changes. */
function Two({ page, next }: { page: (rest: string[]) => ReactNode; next: string[] }) {
  const [rest, setRest] = useState<string[] | null>(null);
  return <><button type="button" onClick={() => setRest(next)}>go on</button>{page(rest ?? ['ssh.service'])}</>;
}
const click = async (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const stale = (text: string) => screen.getByText(text).closest('[data-stale]') !== null;

afterEach(() => vi.useRealTimers());

describe('a page that is opened again from the list beside it', () => {
  it('shows the whole journal, not the service of before', async () => {
    renderArea(<Two page={(rest) => <LogsPage rest={rest} />} next={[]} />, { topics: { journal } });
    expect(await screen.findByText('Only ssh.service')).toBeTruthy();
    await click('go on');
    expect(screen.queryByText('Only ssh.service')).toBeNull();
    expect(screen.getByRole('button', { name: 'Filters' })).toBeTruthy();
  });

  it('lists all programs, not the search of before', async () => {
    renderArea(<Two page={(rest) => <ProcessesPage rest={rest} />} next={[]} />, { topics: { procs: { total: 1, rows: [proc] } } });
    expect((await screen.findByRole('searchbox') as HTMLInputElement).value).toBe('ssh.service');
    await click('go on');
    expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('');
  });
});

describe('a list while the next question is on its way', () => {
  it('of programs stays, greyed', async () => {
    const view = renderArea(<ProcessesPage rest={[]} />, { topics: { procs: { total: 1, rows: [proc] } } });
    await screen.findByText('firefox');
    expect(stale('firefox')).toBe(false);
    listen(view, (name, args) => name === 'procs' && args.sort === 'mem');
    fireEvent.click(screen.getByRole('tab', { name: 'Memory' }));
    expect(stale('firefox')).toBe(true);
    expect(screen.getByPlaceholderText('Search')).toBeTruthy();
  });

  it('of services stays, greyed, but never under the other systemd', async () => {
    const broken = { ...cron, unit: 'apport.service', desc: 'Error reports', active: 'failed', sub: 'failed' };
    const view = renderArea(<ServicesPage />, { topics: { services: { rows: [broken, cron], failed: 1 } } });
    await screen.findByText('Regular jobs');
    listen(view, (name, args) => name === 'services' && (args.state === 'failed' || args.scope === 'user'));
    await click('Filter');
    await click('Failed');
    expect(stale('Error reports')).toBe(true);
    expect(screen.queryByText('Regular jobs')).toBeNull();          // it runs: it never stands under "Failed"
    fireEvent.click(screen.getByRole('tab', { name: 'User' }));
    expect(screen.queryByText('Error reports')).toBeNull();
  });
});

describe('the services to filter the journal by', () => {
  it('say why they are old when a later reading fails', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal, services: { rows: [cron], failed: 0 } } });
    await click('Filters');
    await screen.findByRole('button', { name: 'cron.service' });
    await act(async () => view.link.tell('services', new VpcError('failed', 'systemd does not answer.')));
    expect(screen.getByRole('alert').textContent).toBe('systemd does not answer.Try again');
    expect(screen.getByRole('button', { name: 'cron.service' })).toBeTruthy();
  });
});

describe('the timers', () => {
  const start = async (next: number | null) => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'], now: 1_790_000_000_000 });
    const view = renderArea(<TimersTab />, { topics: { timers: { rows: [{ ...timer, next }] } } });
    const asked = listen(view);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    return () => asked.filter(([name]) => name === 'timers').map(([, args]) => args.turn);
  };
  const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

  it('are read again when the next run of one is over', async () => {
    const turns = await start(1_790_000_060);
    const before = new Set(turns()).size;
    await wait(60_000);
    expect(new Set(turns()).size).toBe(before);
    await wait(6000);
    expect(new Set(turns()).size).toBe(before + 1);
  });

  it('are not read over and over when the PC still tells the run that is over', async () => {
    const turns = await start(1_790_000_060);
    await wait(66_000);
    const after = new Set(turns()).size;
    await wait(600_000);
    expect(new Set(turns()).size).toBe(after);
  });

  it('wait for nothing when no run is planned', async () => {
    const turns = await start(null);
    const before = turns().length;
    await wait(600_000);
    expect(turns()).toHaveLength(before);
  });
});

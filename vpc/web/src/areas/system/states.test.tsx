import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { bars, Late } from '../overview/testing/late.tsx';
import { ContainersPage } from './ContainersPage.tsx';
import { JobCard } from './JobCard.tsx';
import { LogsPage } from './LogsPage.tsx';
import { Pm2Tab } from './Pm2Tab.tsx';
import { PowerPage } from './PowerPage.tsx';
import { ProcessesPage } from './ProcessesPage.tsx';
import { QUICK } from './quick.tsx';
import { operations } from './ServiceSheet.tsx';
import { ServicesPage } from './ServicesPage.tsx';
import { TimersTab } from './TimersTab.tsx';
import { UpdatesPage } from './UpdatesPage.tsx';
import { UsersPage } from './UsersPage.tsx';

type View = ReturnType<typeof renderArea>;
const box = { id: 'ab'.repeat(32), name: 'web', image: 'nginx', state: 'running', status: 'Up 2 days', project: '', cpu: 2, mem: 1024, ports: [] };
const proc = { pid: 100, ppid: 1, start: 5000, name: 'firefox', user: 'mercy', cpu: 8, rss: 1024, nice: 0, unit: '', own: true };
const cron = { unit: 'cron.service', desc: 'Regular jobs', active: 'active', sub: 'running', enabled: 'enabled', mem: 1 };
const timer = { timer: 'fstrim.timer', unit: 'fstrim.service', active: 'active', enabled: 'enabled', next: null, last: null };
const pm2 = { id: 0, name: 'worker', status: 'online', restarts: 1, cpu: 3, mem: 1024 };

/** What one question gets, whatever the topic holds for the others. */
function answer(view: View, when: (name: string, args: any) => boolean, data: unknown): void {
  const real = view.link.topic.bind(view.link);
  const state = { data, error: null, stale: data === null, at: null };
  view.link.topic = (name: string, args: any = {}) => (when(name, args) ? { get: () => state, subscribe: () => () => {} } : real(name, args));
}
const without = (view: View, id: string) => act(async () => view.link.set({ actions: new Map([...view.link.get().actions].filter(([one]) => one !== id)) }));
const click = async (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const button = (name: string) => screen.queryByRole('button', { name });

describe('a reading that fails later keeps the old values and says why', () => {
  it.each([
    ['processes', <ProcessesPage rest={[]} />, 'procs', { total: 1, rows: [proc] }, 'firefox'],
    ['services', <ServicesPage />, 'services', { rows: [cron], failed: 0 }, 'Regular jobs'],
    ['containers', <ContainersPage rest={[]} />, 'containers', { rows: [box] }, 'web'],
    ['timers', <TimersTab />, 'timers', { rows: [timer] }, 'fstrim'],
    ['pm2', <Pm2Tab />, 'pm2', { rows: [pm2] }, 'worker'],
  ])('%s', async (_, page, topic, data, shown) => {
    const view = renderArea(page, { topics: { [topic]: data } });
    await screen.findByText(shown);
    await act(async () => view.link.tell(topic, new VpcError('failed', 'The reading stopped.')));
    expect(screen.getByRole('alert').textContent).toBe('The reading stopped.Try again');
    expect(screen.getByText(shown).closest('[data-stale]')).not.toBeNull();
    // Asked once more: until the PC says something, what is known stays on view and no bars take its place.
    answer(view, (name, args) => name === topic && args.turn === 1, null);
    await click('Try again');
    // The button says that it asks, where the reading can tell when the answer is there; the timers have a reading of their own.
    if (topic === 'timers') expect(screen.queryByRole('alert')).toBeNull();
    else expect(button('Try again')!.getAttribute('aria-busy')).toBe('true');
    expect(screen.getByText(shown).closest('[data-stale]')).not.toBeNull();
  });

  it.each([
    ['processes', <ProcessesPage rest={[]} />], ['services', <ServicesPage />], ['containers', <ContainersPage rest={[]} />], ['timers', <TimersTab />],
    ['pm2', <Pm2Tab />], ['logs', <LogsPage rest={[]} />], ['updates', <UpdatesPage />], ['users', <UsersPage />],
  ])('%s of a PC that never answered draws no bars: it says so once, with a try', async (_, page) => {
    const view = renderArea(page);
    await act(async () => view.link.set({ state: 'offline' }));
    expect(screen.getAllByText(/does not answer/)).toHaveLength(1);
    expect(await bars()).toEqual([]);
    const retry = vi.spyOn(view.link, 'retry').mockResolvedValue();
    await click('Try now');
    expect(retry).toHaveBeenCalledOnce();
  });

  it.each([['power', <PowerPage />], ['users', <UsersPage />]])('%s, opened while the PC is away, draws no bars for the settings either', async (_, page) => {
    const view = renderArea(<Late>{page}</Late>, { topics: { users: { rows: [] } } });       // seen before, so the accounts are on view
    await act(async () => view.link.set({ state: 'offline' }));
    expect(document.querySelector('h1')).not.toBeNull();
    expect(await bars()).toEqual([]);
  });

  it('asks the timers again, which the PC reads once only, when the first reading failed', async () => {
    const view = renderArea(<TimersTab />, { topics: { timers: new VpcError('failed', 'The timers could not be read.') } });
    answer(view, (name, args) => name === 'timers' && args.turn > 0, { rows: [timer] });
    await click('Try again');
    expect(await screen.findByText('fstrim')).toBeTruthy();
  });

  it('offers the unlock when the PC locked itself meanwhile', async () => {
    const view = renderArea(<ContainersPage rest={[]} />, { topics: { containers: { rows: [box] } } });
    await screen.findByText('web');
    await act(async () => view.link.tell('containers', new VpcError('locked', 'mercy is locked.')));
    expect(screen.getByRole('button', { name: 'Unlock mercy' })).toBeTruthy();
  });
});

describe('a page of old values on a phone says that the PC does not answer, and since when', () => {
  it.each([
    ['processes', <ProcessesPage rest={[]} />, 'procs', { total: 1, rows: [proc] }, 'firefox'],
    ['services', <ServicesPage />, 'services', { rows: [cron], failed: 0 }, 'Regular jobs'],
    ['containers', <ContainersPage rest={[]} />, 'containers', { rows: [box] }, 'web'],
    ['timers', <TimersTab />, 'timers', { rows: [timer] }, 'fstrim'],
    ['pm2', <Pm2Tab />, 'pm2', { rows: [pm2] }, 'worker'],
    ['logs', <LogsPage rest={[]} />, 'journal', { rows: [{ t: 1_790_000_000, prio: 6, unit: 'ssh.service', msg: 'a line' }], skipped: 0, cursor: null }, 'a line'],
    ['updates', <UpdatesPage />, 'updates', { apt: [], snap: [], firmware: [], reboot_required: [], auto: true, listed_at: 1_790_000_000 }, 'A program'],
    ['users', <UsersPage />, 'users', { rows: [{ name: 'ajay', full: '', admin: false, me: false }] }, 'ajay'],
    ['power', <PowerPage />, 'sessions', { rows: [] }, 'Logged in'],
  ])('%s', async (_, page, topic, data, shown) => {
    const view = renderArea(page, { topics: { [topic]: data } });
    await screen.findByText(shown);
    expect(screen.queryByText(/does not answer/)).toBeNull();
    await act(async () => view.link.set({ state: 'offline', lastSeen: new Date(2026, 11, 25, 14, 7).getTime() }));
    expect(screen.getByText(/does not answer/).textContent).toMatch(/^mercy does not answer since .*(14:07|2:07)/);
  });
});

describe('the sheets', () => {
  it.each(['paused', 'restarting'])('a %s container can be stopped, not started', async (state) => {
    renderArea(<ContainersPage rest={[]} />, { topics: { containers: { rows: [{ ...box, state }] } } });
    await click(/^web/);
    expect(button('Stop')).toBeTruthy();
    expect(button('Start')).toBeNull();
  });

  it('has no button for an action that the PC does not have', async () => {
    const view = renderArea(<ContainersPage rest={[]} />, { topics: { containers: { rows: [box] } } });
    await without(view, 'container.op');
    await click(/^web/);
    expect([button('Stop'), button('Restart')]).toEqual([null, null]);
    expect(button('Logs')).toBeTruthy();
  });

  it('keeps a service sheet open when the unit leaves the list behind it', async () => {
    const view = renderArea(<ServicesPage />, { topics: { services: { rows: [cron], failed: 0 } } });
    await click(/^cron/);
    await act(async () => view.link.tell('services', { rows: [], failed: 0 }));
    expect(screen.getByRole('dialog').textContent).toContain('cron.service');
  });

  it('offers only Unmask for a unit masked until the next start', () => {
    expect(operations({ ...cron, active: 'inactive', enabled: 'masked-runtime' }, 'system')).toEqual(['unmask']);
  });

  it('names the program that started one, and says when there is no command line', async () => {
    const parent = { ...proc, pid: 1, ppid: 0, name: 'systemd' };
    renderArea(<ProcessesPage rest={[]} />, { topics: { procs: { total: 2, rows: [proc, parent] } } });
    await click(/^firefox/);
    const sheet = screen.getByRole('dialog').textContent;
    expect(sheet).toContain('started by systemd (1)');
    expect(sheet).toContain('It has no command line.');
  });

  it('does not call a program ended when the search for it was cut off', async () => {
    const view = renderArea(<ProcessesPage rest={[]} />, { topics: { procs: { total: 900, rows: [proc] } } });
    const many = Array.from({ length: 500 }, (_, i) => ({ ...proc, pid: 1000 + i }));
    answer(view, (name, args) => name === 'procs' && args.q === '100', { total: 900, rows: many });
    await click(/^firefox/);
    expect(screen.queryByText('It has ended.')).toBeNull();
    expect(button('End')).toBeTruthy();
  });

  it('keeps a timer sheet while the timers are read again after an action', async () => {
    const view = renderArea(<TimersTab />, { topics: { timers: { rows: [timer] } } });
    answer(view, (name, args) => name === 'timers' && args.turn > 0, null);
    await click(/^fstrim/);
    await click('Stop');
    await act(async () => { fireEvent.click(await screen.findByRole('button', { name: /^Stop .*on mercy/ })); });
    await waitFor(() => expect(view.link.ran.some((one) => one.id === 'svc.system')).toBe(true));
    expect(screen.getByRole('heading', { name: 'fstrim.timer' })).toBeTruthy();
    expect(screen.getByText('fstrim.service')).toBeTruthy();
  });

  it('offers no Enable for a static timer and no Run now for one that starts nothing', async () => {
    renderArea(<TimersTab />, { topics: { timers: { rows: [{ ...timer, enabled: 'static', unit: '' }] } } });
    await click(/^fstrim/);
    expect(button('Stop')).toBeTruthy();
    expect([button('Enable'), button('Disable'), button('Run now')]).toEqual([null, null, null]);
    expect(screen.queryByText('Starts')).toBeNull();
  });

  it('a pm2 program that keeps crashing can be stopped, and missing figures are a dash', async () => {
    renderArea(<Pm2Tab />, { topics: { pm2: { rows: [{ ...pm2, status: 'waiting restart', cpu: null, mem: null }] } } });
    expect(await screen.findByText('—, —')).toBeTruthy();
    await click(/^worker/);
    expect(button('Stop')).toBeTruthy();
    expect(button('Start')).toBeNull();
  });
});

describe('small parts', () => {
  it('says that the power mode is unknown when it cannot be read', async () => {
    const PowerMode = QUICK[0].Component;
    renderArea(<PowerMode where="overview" />, { act: () => { throw new VpcError('failed', 'No power profile daemon.'); } });
    expect(await screen.findByText('unknown')).toBeTruthy();
  });

  it('shows a dash, not a bar that never ends, for the power mode of a locked PC', () => {
    const PowerMode = QUICK[0].Component;
    renderArea(<PowerMode where="overview" />, { unlocked: false });
    expect(screen.getByRole('button').textContent).toBe('Power—');
  });

  it('says that a package job did not work', () => {
    renderArea(<JobCard job={{ id: '1', title: 'Install vlc', kind: 'pkg.apt.install', state: 'failed', progress: null, line: 'E: no such package', started: 0, root: true }} />);
    expect(screen.getByText('It did not work.')).toBeTruthy();
  });
});

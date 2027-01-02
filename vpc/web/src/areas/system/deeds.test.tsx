import { act, fireEvent, screen } from '@testing-library/react';
import type { ReactElement } from 'react';
import { describe, expect, it } from 'vitest';
import { askedText, renderArea } from '../../core/testing.tsx';
import { ContainersPage } from './ContainersPage.tsx';
import { Pm2Tab } from './Pm2Tab.tsx';
import { PowerPage } from './PowerPage.tsx';
import { ProcessesPage } from './ProcessesPage.tsx';
import { ServicesPage } from './ServicesPage.tsx';
import { UpdatesPage } from './UpdatesPage.tsx';
import { UsersPage } from './UsersPage.tsx';

const click = async (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const proc = { pid: 100, ppid: 1, start: 5000, name: 'flask', user: 'ajay', cpu: 8, rss: 1024, nice: 0, unit: '', own: true };
const cron = { unit: 'cron.service', desc: 'Regular jobs', active: 'active', sub: 'running', enabled: 'enabled', mem: 1 };
const web = { id: 'ab'.repeat(32), name: 'web', image: 'nginx', state: 'running', status: 'Up 2 days', project: 'site', cpu: 2, mem: 1024, ports: [] };
const worker = { id: 0, name: 'worker', status: 'online', restarts: 1, cpu: 3, mem: 1024 };
const mercy = { name: 'ajay', full: '', admin: true, me: false };
const updates = {
  apt: [{ name: 'htop', from: '1', to: '2', security: false }], snap: [{ name: 'firefox', version: '162' }], firmware: [], reboot_required: [], auto: true, listed_at: 1_790_000_000,
};

describe('each deed is asked with a sentence of its own', () => {
  const stops = 'CVAT stops; its containers are removed.';
  const topics = { containers: { rows: [{ ...web, protect: ['danger', stops] }] }, pm2: { rows: [worker] } };

  it('a container: what stops is said at Stop, not at Restart', async () => {
    renderArea(<ContainersPage rest={[]} />, { pc: 'girni', topics });
    await click(/^web/);
    await click('Restart');
    expect(await askedText()).toBe('Restart web on girni? Colleagues work on girni. It stands still for a moment and runs again.');
  });

  it.each([
    ['online', 'Stop', 'Stop worker on girni? Colleagues may use it: it stands still until somebody starts it again.'],
    ['stopped', 'Start', 'Start worker on girni? Colleagues work on girni.'],
  ])('a pm2 program that is %s: %s', async (status, op, words) => {
    renderArea(<Pm2Tab />, { pc: 'girni', topics: { pm2: { rows: [{ ...worker, status }] } } });
    await click(/^worker/);
    await click(op);
    expect(await askedText()).toBe(words);
  });

  it('a service whose reason is about its stop: after a restart it runs again', async () => {
    const reason = ['danger', 'Databases and sites stop.'];
    renderArea(<ServicesPage />, { topics: { services: { rows: [{ ...cron, protect: { stop: reason, restart: reason } }], failed: 0 } } });
    await click(/^cron/);
    await click('Restart');
    expect(await askedText()).toBe('Restart cron.service on mercy? Databases and sites stop. The service starts again at once.');
  });

  it('the sheet of a protected program says nothing of a deed that nobody chose', async () => {
    renderArea(<ProcessesPage rest={[]} />, { topics: { procs: { total: 1, rows: [{ ...proc, protect: ['danger', stops] }] } } });
    await click(/flask/);
    expect(await screen.findByRole('dialog', { name: 'flask' })).toBeTruthy();
    expect(screen.queryByText(stops)).toBeNull();
    expect(screen.getByRole('button', { name: 'End' }).dataset.kind).toBe('danger');          // never the recommended one
  });
});

describe('a program that keeps the PC on the network', () => {
  it('is not removed: the reason stands there and no button', async () => {
    const refused = 'This app and the way to mercy need network-manager.';
    const found = { install: [], upgrade: [], remove: ['network-manager', 'network-manager-gnome'], refused };
    renderArea(<UpdatesPage />, { topics: { updates, jobs: { rows: [] } }, act: (id) => (id === 'pkg.simulate' ? found : true) });
    await click(/Remove a program/);
    fireEvent.change(await screen.findByLabelText('Name of the program'), { target: { value: 'network-manager' } });
    await click('Check');
    expect(await screen.findByText(refused)).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Remove network-manager/ })).toBeNull();
  });
});

describe('while the PC does not answer nothing can be started', () => {
  const off = (name: string | RegExp) => (screen.getByRole('button', { name }) as HTMLButtonElement).matches(':disabled');
  const away = async (page: ReactElement,topics: object, opens?: RegExp) => {
    const view = renderArea(page, { topics: topics as Record<string, unknown>, caps: { desktop: true } });
    if (opens) await click(opens);
    await act(async () => { await new Promise((done) => { setTimeout(done, 0); }); });
    return () => act(async () => view.link.set({ state: 'offline', lastSeen: Date.now() }));
  };

  it.each([
    ['power', <PowerPage />, { sessions: { rows: [] } }, undefined, ['Restart mercy', 'Lock desktop']],
    ['updates', <UpdatesPage />, { updates, jobs: { rows: [] } }, undefined, ['Check now', 'Upgrade all', 'Refresh all']],
    ['users', <UsersPage />, { users: { rows: [mercy] } }, undefined, ['Add']],
    ['a user', <UsersPage />, { users: { rows: [mercy] } }, /^ajay/, ['Delete with files']],
    ['a program', <ProcessesPage rest={[]} />, { procs: { total: 1, rows: [proc] } }, /^flask/, ['End', 'Lower priority']],
    ['a service', <ServicesPage />, { services: { rows: [cron], failed: 0 } }, /^cron/, ['Stop', 'Restart']],
    ['a container', <ContainersPage rest={[]} />, { containers: { rows: [web] } }, /^web/, ['Stop', 'Restart']],
    ['a pm2 program', <Pm2Tab />, { pm2: { rows: [worker] } }, /^worker/, ['Stop', 'Restart']],
  ])('%s: its keys are grey and the reason stands with them', async (_, page, topics, opens, keys) => {
    const goes = await away(page, topics, opens);
    expect(keys.map(off)).toEqual(keys.map(() => false));
    await goes();
    expect(keys.map(off)).toEqual(keys.map(() => true));
    const place = screen.queryByRole('dialog') ?? document.body;
    expect(place.textContent).toContain('mercy does not answer since');
  });

  it('the output of a container says it above the lines that it has', async () => {
    const goes = await away(<ContainersPage rest={[web.id]} />, { containers: { rows: [web] }, container_logs: { rows: [{ t: 1, stream: 'out', line: 'it listens' }], skipped: 0 } });
    expect(await screen.findByText(/it listens/)).toBeTruthy();
    expect(screen.queryByText(/does not answer/)).toBeNull();
    await goes();
    expect(screen.getByText(/mercy does not answer since/)).toBeTruthy();
    expect(screen.getByText(/it listens/)).toBeTruthy();
  });

  it('nor a program be installed or one snap be updated', async () => {
    const goes = await away(<UpdatesPage />, { updates, jobs: { rows: [] } });
    expect(screen.getAllByRole('button', { name: /Install a program|htop/ })).toHaveLength(2);
    await goes();
    expect(screen.queryByRole('button', { name: /a program|firefox|htop/ })).toBeNull();
    expect(screen.getByRole('switch', { name: 'Automatic updates' }).matches(':disabled')).toBe(true);
  });
});

describe('a row that opens nothing', () => {
  it('a program cannot be chosen while another change runs: there is no button that would upgrade it', async () => {
    const job = { id: 'j1', title: 'Upgrade all packages', kind: 'pkg.apt.upgrade', state: 'running', progress: null, line: '', started: 1, root: true };
    renderArea(<UpdatesPage />, { topics: { updates, jobs: { rows: [job] } } });
    expect(await screen.findByText('Upgrade all packages')).toBeTruthy();
    expect(screen.getByText('htop')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /htop/ })).toBeNull();
  });
});

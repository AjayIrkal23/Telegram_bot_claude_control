import { act, cleanup, fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { askedText, holdToConfirm, renderArea, sayYes, typePin } from '../../core/testing.tsx';
import { UpdatesPage } from './UpdatesPage.tsx';
import { heavyWarning } from './words.ts';

const updates = (over: object = {}) => ({
  apt: [{ name: 'htop', from: '3.4.0', to: '3.4.1', security: false }, { name: 'libc6', from: '2.39', to: '2.40', security: true }, { name: 'linux-image-6.8', from: null, to: '6.8', security: false }],
  snap: [{ name: 'firefox', version: '162' }], firmware: [{ device: 'abc', name: 'UEFI dbx', from: '1', to: '2' }],
  reboot_required: ['dbus', 'libc6'], auto: true, listed_at: 1_790_000_000, ...over,
});
const simulation = { install: ['linux-image-6.8'], upgrade: ['htop', 'libc6'], remove: ['old-lib'] };
const acts = (more: Record<string, unknown> = {}) => (id: string) => ({ 'pkg.simulate': simulation, ...more } as Record<string, unknown>)[id] ?? true;
const show = (options: Parameters<typeof renderArea>[1] = {}) => renderArea(<UpdatesPage />, { ...options, topics: { updates: updates(), jobs: { rows: [] }, ...options.topics } });
const press = (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const ran = (view: ReturnType<typeof show>) => view.link.ran.filter((r) => r.id !== 'power.impact');

describe('the updates', () => {
  it('lists security updates first and marked, and what waits for a restart', async () => {
    show();
    expect(await screen.findByText('Restart due: dbus, libc6')).toBeTruthy();
    const rows = within(screen.getByRole('region', { name: /Programs/ })).getAllByText(/ to |new, /).map((el) => el.textContent);
    expect(rows).toEqual(['2.39 to 2.40', '3.4.0 to 3.4.1', 'new, 6.8']);
    expect(screen.getByText('security')).toBeTruthy();
  });

  it('checks for updates with pkg.apt.refresh', async () => {
    const view = show({ act: acts() });
    await press('Check now');
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'pkg.apt.refresh', signed: true }));
  });

  it('tries the upgrade first, lists what goes, and only then runs pkg.apt.upgrade with the held button', async () => {
    const view = show({ act: acts(), pc: 'girni' });
    await press('Upgrade all');
    expect(await screen.findByText('Removed (1)')).toBeTruthy();
    expect(screen.getByText('old-lib')).toBeTruthy();
    expect(screen.getByText('This replaces the kernel under running work.')).toBeTruthy();
    expect(ran(view).map((r) => r.id)).toEqual(['pkg.simulate']);
    await press('Upgrade 3 packages');
    expect(await askedText()).toMatch(/^Upgrade 3 packages on girni\?/);
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view).map((r) => r.id)).toContain('pkg.apt.upgrade'));
  });

  it('upgrades the chosen ones only', async () => {
    const view = show({ act: acts() });
    fireEvent.click(await screen.findByRole('button', { name: /^htop/ }));
    await press('Upgrade 1 chosen');
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'pkg.simulate', args: { op: 'upgrade', names: ['htop'] } }));
  });

  it('shows the reason and no button when the PC refuses the upgrade', async () => {
    show({ act: acts({ 'pkg.simulate': { install: [], remove: [], upgrade: [], refused: 'apt does not do that: broken' } }) });
    await press('Upgrade all');
    expect(await screen.findByText('apt does not do that: broken')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Upgrade \d+ packages/ })).toBeNull();
  });

  it('removes a package by name after a dry run', async () => {
    const view = show({ act: acts({ 'pkg.simulate': { install: [], upgrade: [], remove: ['htop'] } }) });
    await press(/Remove a program/);
    fireEvent.change(await screen.findByLabelText('Name of the program'), { target: { value: 'htop' } });
    await press('Check');
    expect(await screen.findByText('Removed (1)')).toBeTruthy();
    await press('Remove htop');
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view).at(-1)).toMatchObject({ id: 'pkg.apt.remove', args: { names: ['htop'] } }));
  });

  it('installs an apt program after a dry run', async () => {
    const view = show({ act: acts({ 'pkg.simulate': { install: ['cowsay'], upgrade: [], remove: [] } }) });
    await press(/Install a program/);
    fireEvent.change(await screen.findByLabelText('Name of the program'), { target: { value: 'cowsay' } });
    await press('Check');
    await press('Install cowsay');
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view).at(-1)).toMatchObject({ id: 'pkg.apt.install', args: { names: ['cowsay'] } }));
  });

  it('installs and removes a snap by name', async () => {
    for (const [sheet, id] of [[/Install a program/, 'pkg.snap.install'], [/Remove a program/, 'pkg.snap.remove']] as const) {
      const view = show({ act: acts() });
      await press(sheet);
      fireEvent.click(await screen.findByRole('tab', { name: 'Snap' }));
      fireEvent.change(screen.getByLabelText('Name of the program'), { target: { value: 'vlc' } });
      await press(/^(Install|Remove vlc)$/);
      await holdToConfirm();
      await typePin();
      await vi.waitFor(() => expect(ran(view).at(-1)).toMatchObject({ id, args: { name: 'vlc' } }));
      cleanup();
    }
  });

  it('refreshes snaps and updates firmware', async () => {
    const view = show({ act: acts() });
    await press('Refresh all');
    await sayYes();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'pkg.snap.refresh' }));
    await press(/UEFI dbx/);
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view).at(-1)).toMatchObject({ id: 'pkg.firmware.update', args: { device: 'abc' } }));
  });

  it('switches automatic updates', async () => {
    const view = show({ act: acts() });
    fireEvent.click(await screen.findByRole('switch', { name: 'Automatic updates' }));
    await sayYes();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'sys.auto_updates', args: { on: false } }));
  });

  it('finds a package job that runs, again, after the page was closed', async () => {
    const jobs = { rows: [{ id: 'j1', title: 'Upgrade all packages', kind: 'pkg.apt.upgrade', state: 'running', progress: 0.5, line: 'Unpacking libc6', started: 1, root: true }] };
    show({ topics: { jobs } });
    expect(await screen.findByText('Unpacking libc6')).toBeTruthy();
    cleanup();
    show({ topics: { jobs } });
    expect(await screen.findByText('Unpacking libc6')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Upgrade/ })).toBeNull();        // one at a time
  });

  it('forgets an old failure once a later job went well', async () => {
    const job = (id: string, state: string, line: string) => ({ id, title: 'Upgrade', kind: 'pkg.apt.upgrade', state, progress: null, line, started: 1, root: true });
    show({ topics: { jobs: { rows: [job('j3', 'done', 'fine'), job('j2', 'failed', 'broke long ago')] } } });
    expect(await screen.findByText('Restart due: dbus, libc6')).toBeTruthy();
    expect(screen.queryByText('broke long ago')).toBeNull();
  });

  it('offers full access when snapd asked for it', async () => {
    const view = show({ act: acts(), topics: { jobs: { rows: [{ id: 'j2', title: 'Install code', kind: 'pkg.snap.install', state: 'failed', progress: null, line: 'error: run with --classic', started: 1, root: true }] } } });
    await press('Install code with full access');
    expect(await askedText()).toMatch(/^Install code with full access on mercy\? It can then read and change every file on mercy;/);
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'pkg.snap.install', args: { name: 'code', classic: true } }));
  });

  it('with list_only it has no buttons and the switch only turns off', async () => {
    show({ switches: { updates: 'list_only' }, topics: { updates: updates({ auto: false }) } });
    expect(await screen.findByText('This PC only lists updates.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Check now' })).toBeNull();
    expect(screen.queryByRole('button', { name: /Upgrade|Install a|Refresh all/ })).toBeNull();
    expect((screen.getByRole('switch', { name: 'Automatic updates' }) as HTMLButtonElement).disabled).toBe(true);
  });

  const job = (state: string) => ({ id: 'j1', title: 'Upgrade', kind: 'pkg.apt.upgrade', state, progress: null, line: 'x', started: 1, root: true });

  // The second reading gets no answer yet: what stands on the page then is what the page kept.
  it.each([['running'], [undefined]])('reads again when a job ends (seen before as %s), and keeps the list on view meanwhile', async (seen) => {
    let reads = 0;
    const view = show({ topics: { updates: () => (reads++ ? undefined : updates()), jobs: { rows: seen ? [job(seen)] : [] } } });
    expect(await screen.findByText('htop')).toBeTruthy();
    await act(async () => view.link.tell('jobs', { rows: [job('done')] }));
    expect(reads).toBe(2);
    expect(screen.getByText('htop')).toBeTruthy();
  });

  it('while a package job runs it starts no second change of apt', async () => {
    show({ topics: { jobs: { rows: [job('running')] } } });
    expect((await screen.findByRole('button', { name: 'Check now' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByRole('button', { name: /a program/ })).toBeNull();
    expect(screen.getAllByText('Another change runs')).toHaveLength(2);
  });

  it('forgets a chosen program that is no longer in the list', async () => {
    const view = show();
    fireEvent.click(await screen.findByRole('button', { name: /^htop/ }));
    expect(screen.getByRole('button', { name: 'Upgrade 1 chosen' })).toBeTruthy();
    await act(async () => view.link.tell('updates', updates({ apt: [{ name: 'vim', from: '1', to: '2', security: false }] })));
    expect(screen.getByRole('button', { name: 'Upgrade all' })).toBeTruthy();
  });

  it('offers to try again when the list cannot be read', async () => {
    let reads = 0;
    show({ topics: { updates: () => (reads++ ? updates() : new VpcError('failed', 'apt could not say what would be upgraded.')) } });
    expect(await screen.findByText('apt could not say what would be upgraded.')).toBeTruthy();
    await press('Try again');
    expect(await screen.findByText('htop')).toBeTruthy();
  });

  const check = async (name: string) => {
    await press(/Install a program/);
    fireEvent.change(await screen.findByLabelText('Name of the program'), { target: { value: name } });
    await press('Check');
  };
  const field = () => (screen.getByLabelText('Name of the program') as HTMLInputElement).value;

  it('keeps the name after a dry run, and offers no button when nothing would change', async () => {
    show({ act: acts({ 'pkg.simulate': { install: [], upgrade: [], remove: [] } }) });
    await check('htop');
    expect(await screen.findByText('Nothing would change: it is installed already.')).toBeTruthy();
    expect(field()).toBe('htop');
    expect(screen.queryByRole('button', { name: 'Install htop' })).toBeNull();
  });

  it('after a dry run that failed the name and Check stay', async () => {
    show({ act: (id) => { if (id === 'pkg.simulate') throw new VpcError('bad_args', 'There is no package htopp.'); return true; } });
    await check('htopp');
    expect(await screen.findByText('There is no package htopp.')).toBeTruthy();
    expect(field()).toBe('htopp');
    expect(screen.getByRole('button', { name: 'Check' })).toBeTruthy();
  });

  it('takes one snap at a time, and drops none silently', async () => {
    const view = show({ act: acts() });
    await press(/Install a program/);
    fireEvent.click(await screen.findByRole('tab', { name: 'Snap' }));
    fireEvent.change(screen.getByLabelText('Name of the program'), { target: { value: 'vlc code' } });
    await press('Install');
    expect(await screen.findByText('One snap at a time.')).toBeTruthy();
    expect(field()).toBe('vlc code');
    expect(ran(view)).toEqual([]);
  });

  it('says one package, not one packages', async () => {
    show({ act: acts({ 'pkg.simulate': { install: [], upgrade: ['htop'], remove: [] } }) });
    await press('Upgrade all');
    await press('Upgrade 1 package');
    expect(await askedText()).toMatch(/^Upgrade 1 package on mercy\?/);
  });

  it('refreshes one snap and names it in the question', async () => {
    const view = show({ act: acts() });
    await press(/^firefox/);
    expect(await askedText()).toBe('Update firefox on mercy?');
    await sayYes();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'pkg.snap.refresh', args: { name: 'firefox' } }));
  });

  it('draws no button for what the PC does not have', async () => {
    const view = show();
    await screen.findByRole('button', { name: 'Check now' });
    await act(async () => view.link.set({ actions: new Map() }));
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.queryByRole('switch')).toBeNull();
    expect(screen.getByText('htop')).toBeTruthy();
  });

  it('warns on a PC that others use only about what the list holds', () => {
    expect(heavyWarning(['nvidia-driver-550', 'mariadb-server', 'postgresql-16', 'linux-image-6.8.0-163'])).toBe(
      'This replaces the NVIDIA driver stack, MariaDB, PostgreSQL and the kernel under running work.');
    expect(heavyWarning(['htop'])).toBeNull();
  });
});

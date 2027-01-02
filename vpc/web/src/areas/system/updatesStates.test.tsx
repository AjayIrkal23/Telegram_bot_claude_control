import { act, cleanup, fireEvent, screen, within } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { holdToConfirm, renderArea, sayYes, typePin } from '../../core/testing.tsx';
import { UpdatesPage } from './UpdatesPage.tsx';

const row = (name: string, security = false) => ({ name, from: '1', to: '2', security });
const updates = (over: object = {}) => ({
  apt: [row('htop'), row('vim')], snap: [{ name: 'firefox', version: '162' }], firmware: [{ device: 'abc', name: 'UEFI dbx', from: '1', to: '2' }],
  reboot_required: [], auto: true, listed_at: 1_790_000_000, ...over,
});
const job = (id: string, kind: string, state: string, line: string) => ({ id, title: `Job ${id}`, kind, state, progress: null, line, started: 1, root: true });
const plan = (over: object = {}) => ({ install: [], upgrade: [], remove: [], ...over });
type Options = Parameters<typeof renderArea>[1] & object;
const show = (options: Options = {}) => renderArea(<UpdatesPage />, { ...options, topics: { updates: updates(), jobs: { rows: [] }, ...options.topics } });
const press = (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const off = (name: string | RegExp) => (screen.getByRole('button', { name }) as HTMLButtonElement).disabled;
const ran = (view: ReturnType<typeof show>, id: string) => view.link.ran.filter((one) => one.id === id);
const gone = new VpcError('failed', 'apt could not say what would be upgraded.');

afterEach(() => { vi.useRealTimers(); });

describe('what is upgraded is what was tried out', () => {
  it('stays with the chosen program when another job ends while the sheet is open', async () => {
    const view = show({ act: (id) => (id === 'pkg.simulate' ? plan({ upgrade: ['htop'] }) : true), topics: { jobs: { rows: [job('j1', 'pkg.snap.refresh', 'done', 'fine')] } } });
    await press(/^htop/);
    await press('Upgrade 1 chosen');
    await screen.findByRole('button', { name: 'Upgrade 1 package' });
    await act(async () => view.link.tell('jobs', { rows: [job('j2', 'pkg.apt.refresh', 'done', 'read'), job('j1', 'pkg.snap.refresh', 'done', 'fine')] }));
    await press('Upgrade 1 package');
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view, 'pkg.apt.upgrade')).toHaveLength(1));
    expect(ran(view, 'pkg.apt.upgrade')[0].args).toEqual({ names: ['htop'] });          // without names it is everything
  });
});

describe('while a package job runs', () => {
  const two = { rows: [job('j2', 'pkg.snap.refresh', 'done', 'firefox refreshed'), job('j1', 'pkg.apt.upgrade', 'running', 'Unpacking libc6')] };

  it('shows it, and starts no second one, also when a newer job is over', async () => {
    show({ topics: { jobs: two } });
    expect(await screen.findByText('Unpacking libc6')).toBeTruthy();
    expect(off('Check now')).toBe(true);
    expect(screen.queryByRole('button', { name: /^Upgrade/ })).toBeNull();
  });

  it('starts no snap and no firmware', async () => {
    show({ topics: { jobs: two } });
    await screen.findByText('Unpacking libc6');
    expect(off('Refresh all')).toBe(true);
    expect(screen.queryByRole('button', { name: /^firefox/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /^UEFI/ })).toBeNull();
    expect(screen.getByText('UEFI dbx')).toBeTruthy();
  });
});

describe('apt takes its time', () => {
  const after = (ms: number) => act(async () => { vi.advanceTimersByTime(ms); });

  it('says so in place of "has not answered", for the list and for the dry run', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    show({ topics: { updates: undefined } });
    await after(11_000);
    expect(screen.getByRole('status').textContent).toMatch(/^Looking for updates on mercy\./);
    expect(screen.queryByText(/has not answered/)).toBeNull();
    cleanup();
    show({ act: (id) => (id === 'pkg.simulate' ? new Promise(() => {}) : true) });
    await press('Upgrade all');
    await after(11_000);
    expect(screen.getByRole('status').textContent).toMatch(/^mercy tries the upgrade out first\./);
    expect(screen.queryByText(/has not answered/)).toBeNull();
  });

  it('without a connection it says at once that the PC does not answer, and while it connects not that it searches', async () => {
    const view = show({ topics: { updates: undefined } });
    await act(async () => view.link.set({ state: 'connecting' }));
    expect(screen.queryByText(/Looking for updates/)).toBeNull();
    await act(async () => view.link.set({ state: 'offline' }));
    expect(screen.getByText('mercy does not answer.')).toBeTruthy();
    expect(screen.queryByText(/Looking for updates/)).toBeNull();
  });

  it('a dry run that failed can be tried again', async () => {
    let tries = 0;
    show({ act: (id) => { if (id === 'pkg.simulate' && !tries++) throw gone; return id === 'pkg.simulate' ? plan({ upgrade: ['htop'] }) : true; } });
    await press('Upgrade all');
    expect(await screen.findByText(gone.msg)).toBeTruthy();
    await press('Try again');
    expect(await screen.findByRole('button', { name: 'Upgrade 1 package' })).toBeTruthy();
    expect(screen.queryByText(gone.msg)).toBeNull();
  });
});

describe('reading the list again', () => {
  it('the switch shows what the PC confirmed at once, and a reading that failed is said above the old list', async () => {
    let reads = 0;
    show({ topics: { updates: () => (reads++ ? gone : updates()) } });
    fireEvent.click(await screen.findByRole('switch', { name: 'Automatic updates' }));
    await sayYes();
    await vi.waitFor(() => expect(reads).toBe(2));
    expect(screen.getByRole('switch', { name: 'Automatic updates' }).getAttribute('aria-checked')).toBe('false');
    expect(screen.getByRole('alert').textContent).toContain(gone.msg);
    expect(screen.getByText('htop').closest('[data-stale]')!.className).not.toBe('');          // the class greys it
    await press('Try again');
    expect(reads).toBe(3);
  });

  it('says under the old list that the new one is on its way', async () => {
    let reads = 0;
    const view = show({ topics: { updates: () => (reads++ ? undefined : updates()), jobs: { rows: [job('j1', 'pkg.apt.upgrade', 'running', 'Unpacking')] } } });
    expect(await screen.findByText(/^Checked /)).toBeTruthy();
    await act(async () => view.link.tell('jobs', { rows: [job('j1', 'pkg.apt.upgrade', 'done', 'fine')] }));
    expect(screen.getByText('Looking again, this can take half a minute.')).toBeTruthy();
    expect(screen.getByText('htop')).toBeTruthy();
  });

  it('does not show the list of before an upgrade to somebody who comes back to the page', async () => {
    let reads = 0;
    const Visits = () => {
      const [here, setHere] = useState(true);
      return <><button type="button" onClick={() => setHere(!here)}>leave or return</button>{here && <UpdatesPage />}</>;
    };
    const view = renderArea(<Visits />, { topics: {
      updates: () => (reads++ ? updates({ apt: [row('vim')] }) : updates()), jobs: { rows: [job('j1', 'pkg.apt.upgrade', 'running', 'Unpacking')] },
    } });
    expect(await screen.findByText('htop')).toBeTruthy();
    await act(async () => view.link.tell('jobs', { rows: [job('j1', 'pkg.apt.upgrade', 'done', 'fine')] }));
    expect(screen.queryByText('htop')).toBeNull();
    await press('leave or return');
    await press('leave or return');
    expect(await screen.findByText('vim')).toBeTruthy();
    expect(screen.queryByText('htop')).toBeNull();
  });
});

describe('the list', () => {
  it('stands there on a locked PC too, without a second button beside the one that unlocks', async () => {
    const view = show({ unlocked: false });
    expect(await screen.findByText('htop')).toBeTruthy();
    expect(screen.queryByText('Check now')).toBeNull();
    await act(async () => view.link.set({ unlocked: true }));
    expect(screen.getByText('Check now')).toBeTruthy();
  });

  it('shows ten of a long one, those for security first, and the rest when he asks', async () => {
    show({ topics: { updates: updates({ apt: [...Array.from({ length: 30 }, (_, i) => row(`lib-${i}`)), row('openssl', true)] }) } });
    const list = within(await screen.findByRole('region', { name: /^Programs/ }));
    expect(list.getAllByRole('button').map((one) => one.textContent)).toHaveLength(11);
    expect(list.getAllByRole('button')[0].textContent).toContain('openssl');
    await press('Show 21 more');
    expect(list.getAllByRole('button')).toHaveLength(31);
  });

  it('does not say that everything is up to date while a snap waits', async () => {
    show({ topics: { updates: updates({ apt: [], firmware: [] }) } });
    expect(await screen.findByText('Nothing new here.')).toBeTruthy();
    expect(screen.queryByText('Everything is up to date.')).toBeNull();
    cleanup();
    show({ topics: { updates: updates({ apt: [], firmware: [], snap: [] }) } });
    expect(await screen.findByText('Everything is up to date.')).toBeTruthy();
  });
});

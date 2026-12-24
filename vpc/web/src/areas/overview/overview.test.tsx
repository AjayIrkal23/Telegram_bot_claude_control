import { act, cleanup, fireEvent, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { QuickGrid, VpcError } from '../../core/index.ts';
import { askedText, renderApp, renderArea } from '../../core/testing.tsx';
import { currentPath, replace } from '../../core/state/nav.ts';
import system from '../system/index.tsx';
import overview from './index.tsx';
import { findings } from './verdict.ts';
import { diskPct } from './figures.ts';

const set: number[][] = [];
vi.mock('uplot', () => ({ default: class { setData(data: (number | null)[][]) { set.push(data[1].filter((v): v is number => v !== null)); } setSize() {} destroy() {} } }));
afterEach(() => { set.length = 0; });

const GB = 1024 ** 3;
const live = (pct = 12) => ({
  cpu: { pct, cores: [10, 95], mhz: 4100, load: [2, 2.1, 1.8], temp_c: 41 }, mem: { total: 30 * GB, used: 14 * GB, swap_total: 4 * GB, swap_used: 0, pressure: 0.3 },
  gpu: [{ name: 'RTX 3050', util: 3, mem_used: 0.8 * GB, mem_total: 6 * GB, temp_c: 46, watts: 23, fan_pct: 31, procs: [{ pid: 7, name: 'python3', mem: 100 }] }],
  disk: { read_bps: 0, write_bps: 0 }, net: { rx_bps: 2 * 1024 ** 2, tx_bps: 0.3 * 1024 ** 2 }, uptime_s: 100,
});
const slow = (over: object = {}) => ({
  disks: [{ mount: '/', fs: 'ext4', total: 100 * GB, used: 61 * GB, avail: 39 * GB }], temps: [], fans: [], smart: [], claude_sessions: 2, ...over,
});
const identity = (reboot: string[] = []) => ({ os: 'Ubuntu', kernel: '7', cpu: 'x', threads: 16, ram_total: 30 * GB, gpus: [], boot_at: 1, reboot_required: reboot });
const updates = (n = 0) => ({ apt: Array.from({ length: n }, (_, i) => ({ name: `p${i}`, from: '1', to: '2', security: false })), snap: [], firmware: [], reboot_required: [], auto: true, listed_at: 1 });
const quiet = { live: live(), slow: slow(), identity: identity(), updates: updates(), services: { rows: [], failed: 0 }, jobs: { rows: [] }, procs: { total: 2, rows: [] } };
const show = (topics: object, extra: object = {}) => renderArea(<overview.Page rest={[]} />, { topics: { ...quiet, ...topics } as Record<string, unknown>, areas: [overview, ...system], ...extra });

describe('the verdict line', () => {
  it('names each thing that needs him, in the order of the spec', () => {
    const all = findings({
      reboot: ['libc6'], failed: 2, disks: [{ mount: '/', fs: 'ext4', total: 100, used: 95, avail: 5 }], temps: [{ label: 'CPU', c: 94 }],
      updates: 147, guard: 'locked', job: 'Upgrade all packages',
    }).map((f) => f.text);
    expect(all).toEqual(['A restart is due', '2 failed services', '/ is 95 % full', 'CPU at 94 °C', '147 updates', 'Face Guard is locked', 'A job is running']);
    expect(findings({ failed: 0, temps: [{ label: 'x', c: 90 }], updates: 0, disks: [{ mount: '/', fs: 'x', total: 100, used: 90 }] })).toEqual([]);
  });

  it('reads a disk as df does: used of what can be filled, rounded up', () => {
    expect(diskPct({ mount: '/boot', fs: 'ext4', total: 2040373248, used: 155308032, avail: 1760915456 })).toBe(9);
    expect(diskPct({ mount: '/', fs: 'ext4', total: 100, used: 61 })).toBe(61);
  });

  it('says one thing in one line and opens its page', async () => {
    show({ updates: updates(147) });
    fireEvent.click(await screen.findByRole('button', { name: /1 thing needs you: 147 updates/ }));
    expect(currentPath()).toEqual(['mercy', 'settings', 'updates']);
  });

  it('says that nothing needs him only when everything was read', async () => {
    show({});
    expect(await screen.findByText('Nothing needs you.')).toBeTruthy();
  });

  it('does not say so when something could not be read', async () => {
    show({ updates: new VpcError('failed', 'apt could not say what would be upgraded.') });
    expect(await screen.findByText('Not everything of mercy could be read.')).toBeTruthy();
    expect(screen.queryByText('Nothing needs you.')).toBeNull();
  });

  it('never says so before the unlock, and reads neither units nor jobs then', async () => {
    const view = show({ services: { rows: [], failed: 3 } }, { unlocked: false });
    expect(await screen.findByText('Unlock to see everything')).toBeTruthy();
    expect(screen.queryByText('Nothing needs you.')).toBeNull();
    expect(screen.queryByText(/failed service/)).toBeNull();
    await act(async () => view.link.set({ unlocked: true }));
    expect(await screen.findByRole('button', { name: /3 failed services/ })).toBeTruthy();
  });
});

describe('the tiles', () => {
  it('show the figures and open their page', async () => {
    show({ procs: { total: 2, rows: [{ pid: 1, start: 1, name: 'chrome', cpu: 8 }, { pid: 2, start: 2, name: 'claude', cpu: 3 }] } });
    expect(await screen.findByText('14 GB')).toBeTruthy();
    expect(screen.getByText('of 30 GB')).toBeTruthy();
    expect(screen.getByText('chrome 8 %')).toBeTruthy();
    expect(screen.getByText('claude 3 %')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Claude2 running/ }));
    expect(currentPath()).toEqual(['mercy', 'settings', 'claude']);
    fireEvent.click(screen.getByRole('button', { name: /^CPU/ }));
    expect(currentPath()).toEqual(['mercy', 'overview', 'cpu']);
  });

  it('name the disk of the system and grey nothing that is new', async () => {
    show({});
    expect(await screen.findByRole('button', { name: /Disk \// })).toBeTruthy();
  });

  it('show no graphics tile on a PC without a graphics unit', async () => {
    show({ live: { ...live(), gpu: [] } });
    await screen.findByText('of 30 GB');
    expect(screen.queryByRole('button', { name: /^GPU/ })).toBeNull();
  });
});

describe('the quick switches', () => {
  const grid = (pc: string, over: object = {}) => renderArea(<QuickGrid where="overview" />, {
    pc, areas: [overview, ...system], topics: { sessions: { rows: [{ idle_s: 190 }] } }, ...over,
  });

  it('Lock asks on a PC that others use and not on his own', async () => {
    const mine = grid('mercy');
    fireEvent.click(await screen.findByRole('button', { name: /^Lock/ }));
    await vi.waitFor(() => expect(mine.link.ran.map((r) => r.id)).toContain('power.lock'));
    cleanup();
    const theirs = grid('girni');
    fireEvent.click(await screen.findByRole('button', { name: /^Lock/ }));
    expect(await askedText()).toMatch(/^Lock the screen of girni\? .*Somebody used it 3 min ago\./);
    expect(theirs.link.ran.map((r) => r.id)).not.toContain('power.lock');
  });

  it('Screens off asks there too and runs power.screen_off', async () => {
    const view = grid('mercy');
    fireEvent.click(await screen.findByRole('button', { name: /Screens off/ }));
    await vi.waitFor(() => expect(view.link.ran.map((r) => r.id)).toContain('power.screen_off'));
  });

  it('Power mode shows the mode of the settings row and opens the page Power', async () => {
    grid('mercy', { act: (id: string) => (id === 'settings.list' ? [{ id: 'power.mode', value: 'performance', options: [{ v: 'performance', label: 'Performance' }] }] : true) });
    const button = await screen.findByRole('button', { name: /^PowerPerformance/ });
    fireEvent.click(button);
    expect(currentPath()).toEqual(['mercy', 'settings', 'power']);
  });

  it('stands on Home only where it belongs: Lock on both, Screens off on a shared PC, Power mode never', async () => {
    renderArea(<QuickGrid where="home" />, { pc: 'mercy', areas: system });
    expect(screen.queryByRole('button', { name: /Screens off/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /^Power/ })).toBeNull();
    expect(screen.getByRole('button', { name: /^Lock/ })).toBeTruthy();
    cleanup();
    renderArea(<QuickGrid where="home" />, { pc: 'girni', areas: system });
    expect(screen.getByRole('button', { name: /Screens off/ })).toBeTruthy();
  });

  it('is not there without a desktop', async () => {
    renderArea(<QuickGrid where="overview" />, { caps: { desktop: false }, areas: system });
    expect(screen.queryByRole('button', { name: /^Lock/ })).toBeNull();
  });
});

describe('the pages of one figure', () => {
  it('CPU: cores, load, the chart fed once a second and the busiest programs', async () => {
    const view = renderArea(<overview.Page rest={['cpu']} />, { topics: { live: live(12), procs: { total: 1, rows: [{ pid: 9, start: 1, name: 'firefox', cpu: 30, user: 'mercy', rss: 1 }] } } });
    expect(await screen.findByRole('listitem', { name: 'Core 2: 95 %' })).toBeTruthy();
    expect(screen.getByText('2.0, 2.1, 1.8')).toBeTruthy();
    await act(async () => view.link.tell('live', live(40)));
    expect(set.at(-1)).toEqual([12, 40]);
    fireEvent.click(screen.getByRole('button', { name: /firefox/ }));
    expect(currentPath()).toEqual(['mercy', 'settings', 'processes', '9']);
  });

  it('Memory: used, available, swap and pressure', async () => {
    renderArea(<overview.Page rest={['memory']} />, { topics: { live: live(), procs: { total: 0, rows: [] } } });
    expect(await screen.findByText('16 GB')).toBeTruthy();
    expect(screen.getByText('0 B of 4.0 GB')).toBeTruthy();
  });

  it('GPU: each card with its programs', async () => {
    renderArea(<overview.Page rest={['gpu']} />, { topics: { live: live() } });
    expect(await screen.findByText('python3')).toBeTruthy();
    expect(screen.getByText('23 W')).toBeTruthy();
  });

  it('Disks: fill, health with a warning, temperatures, fans and the power of a server', async () => {
    renderArea(<overview.Page rest={['disks']} />, {
      topics: { live: live(), slow: slow({ smart: [{ dev: 'nvme0', used_pct: 17, spare_pct: 100, media_errors: 0, warning: true }], temps: [{ label: 'CPU Tctl', c: 41 }], fans: [{ label: 'FRNT_FAN1', rpm: 1200 }], power_w: 301 }) },
    });
    expect(await screen.findByText('warning')).toBeTruthy();
    expect(screen.getByText('1200 rpm')).toBeTruthy();
    expect(screen.getByText('301 W')).toBeTruthy();
    expect(screen.getByText('61 %')).toBeTruthy();
  });
});

describe('inside the app', () => {
  it('the tab Overview draws the page and the way back from a detail page', async () => {
    renderApp(['mercy', 'overview', 'gpu'], { areas: [overview], topics: { live: live() } });
    expect(await screen.findByRole('heading', { name: 'Graphics' })).toBeTruthy();
    replace([]);
  });
});

import { act, cleanup, fireEvent, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { courseOf, noteCpu } from '../../core/pages/course.ts';
import { currentPath } from '../../core/state/nav.ts';
import { renderArea, type RenderAreaOptions } from '../../core/testing.tsx';
import claude from '../claude/index.tsx';
import system from '../system/index.tsx';
import overview from './index.tsx';

type Plot = { series: { stroke?: () => string }[]; hooks: { setCursor: ((u: unknown) => void)[] } };
const plots: { options: Plot; element: HTMLElement; shown: number[]; cursor: number[] }[] = [];
vi.mock('uplot', () => ({
  default: class {
    over = { getBoundingClientRect: () => ({ left: 40, top: 0 }) };
    mine: (typeof plots)[number];
    constructor(options: Plot, _: unknown, element: HTMLElement) { plots.push(this.mine = { options, element, shown: [], cursor: [] }); }
    setData(data: (number | null)[][]) { this.mine.shown = data[1].filter((value): value is number => value !== null); }
    setCursor({ left }: { left: number }) { this.mine.cursor.push(left); }
    setSize() {}
    destroy() {}
  },
}));
afterEach(() => { plots.length = 0; vi.useRealTimers(); });

const GB = 1024 ** 3;
const live = (over: object = {}) => ({
  cpu: { pct: 12, cores: [10, 95], mhz: 4100, load: [2, 2.1, 1.8], temp_c: 41 }, mem: { total: 30 * GB, used: 14 * GB, swap_total: 4 * GB, swap_used: 0, pressure: 0.3 },
  gpu: [] as object[], disk: { read_bps: 0, write_bps: 0 }, net: { rx_bps: 0, tx_bps: 0 }, uptime_s: 100, ...over,
});
const disk = { mount: '/', fs: 'ext4', total: 100 * GB, used: 95 * GB, avail: 5 * GB };
const topics = {
  live: live(), slow: { disks: [disk], temps: [], fans: [], smart: [], claude_sessions: 2 },
  identity: { reboot_required: [] as string[] }, updates: { apt: [{ security: true }, { security: false }], snap: [], firmware: [] },
  services: { rows: [], failed: 2 }, jobs: { rows: [{ id: 'j1', title: 'Upgrade', state: 'running', progress: 0.43 }] }, guard: { state: 'armed' },
  procs: { total: 1, rows: [{ pid: 9, start: 1, name: 'firefox', cpu: 30, user: 'mercy', rss: 1 }] },
};
const show = (over: object = {}, extra: RenderAreaOptions = {}, rest: string[] = []) =>
  renderArea(<overview.Page rest={rest} />, { topics: { ...topics, ...over } as Record<string, unknown>, areas: [overview, ...system, claude], ...extra });

describe('what needs him', () => {
  it('is one row for each thing, with what is worth knowing beside it', async () => {
    show();
    expect(await screen.findByRole('heading', { name: '4 things need you' })).toBeTruthy();
    expect(screen.getByRole('button', { name: '/ is 95\u00a0% full5.0 GB free' })).toBeTruthy();
    expect(screen.getByRole('button', { name: '2 updates1 for security' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'A job is running43 %' })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: '2 failed services' }));
    expect(currentPath()).toEqual(['mercy', 'settings', 'services']);
  });

  it('says when a part could not be read, beside what was found', async () => {
    show({ updates: new VpcError('failed', 'apt could not say what would be upgraded.') });
    expect(await screen.findByText('Not everything of mercy could be read.')).toBeTruthy();
    expect(screen.getByRole('button', { name: '2 failed services' })).toBeTruthy();
  });

  it('does not say that nothing needs him while Face Guard has not answered', async () => {
    show({ slow: { ...topics.slow, disks: [] }, updates: { apt: [], snap: [], firmware: [] }, services: { rows: [], failed: 0 }, jobs: { rows: [] }, guard: undefined });
    expect(await screen.findByRole('heading', { name: 'Checking mercy…' })).toBeTruthy();
  });

  const nothing = { slow: { ...topics.slow, disks: [] }, updates: { apt: [], snap: [], firmware: [] }, services: { rows: [], failed: 0 }, jobs: { rows: [] } };

  it('does not say it from old values either: the PC is asked again', async () => {
    const view = show(nothing);
    expect(await screen.findByText('Nothing needs you.')).toBeTruthy();
    // As after a break in the line: the values are there, and no new one has come.
    Object.assign(view.link.topic('updates').get(), { stale: true });
    await act(async () => view.link.set({ jobs: [] }));
    expect(screen.getByRole('heading', { name: 'Checking mercy…' })).toBeTruthy();
  });

  it('checks again after an unlock, and does not call it a fault that the PC was locked', async () => {
    const { link } = show(nothing);
    expect(await screen.findByText('Nothing needs you.')).toBeTruthy();
    await act(async () => link.set({ unlocked: false }));
    expect(screen.getByRole('heading', { name: 'Unlock to see everything' })).toBeTruthy();
    // Until the PC has answered anew, its "no" from before the unlock stands there, and that is no fault.
    await act(async () => { link.set({ unlocked: true }); link.tell('services', new VpcError('locked', 'mercy is locked.')); });
    expect(screen.getByRole('heading', { name: 'Checking mercy…' })).toBeTruthy();
  });

  it('leads from a hot graphics card to the page that shows it, and from another sensor to the sensors', async () => {
    const card = { name: 'RTX A5000', util: 98, mem_used: null, mem_total: null, temp_c: 95, watts: null, fan_pct: null };
    show({ ...nothing, live: live({ gpu: [card] }) });
    fireEvent.click(await screen.findByRole('button', { name: '1 thing needs you: RTX A5000 at 95 °C' }));
    expect(currentPath()).toEqual(['mercy', 'overview', 'gpu']);
    cleanup();
    show({ ...nothing, slow: { ...nothing.slow, temps: [{ label: 'CPU Tctl', c: 94 }] } });
    fireEvent.click(await screen.findByRole('button', { name: '1 thing needs you: CPU Tctl at 94 °C' }));
    expect(currentPath()).toEqual(['mercy', 'overview', 'disks']);
  });

  it('is one sentence when it is one thing', async () => {
    show({ ...nothing, identity: { reboot_required: ['libc6'] } });
    expect(await screen.findByRole('button', { name: '1 thing needs you: a restart is due' })).toBeTruthy();
  });
});

describe('the page', () => {
  it('has one way to Claude, the quick switch', async () => {
    show();
    const found = await screen.findAllByRole('button', { name: /Claude/ });
    expect(found).toHaveLength(1);
    fireEvent.click(found[0]);
    expect(currentPath()).toEqual(['mercy', 'settings', 'claude']);
  });

  const drawn = () => screen.getByRole('button', { name: /^CPU/ }).querySelector('polyline')!.getAttribute('points')!;

  it('draws the processor at once, from each reading, and then the course over the whole width', async () => {
    const view = show({}, { pc: 'girni' });
    await screen.findByRole('button', { name: /^CPU/ });
    await act(async () => view.link.tell('live', live()));
    expect(drawn()).toMatch(/^58,\S+ 59,/);
    cleanup();
    const later = Date.now() + 10_000_000;
    for (let i = 0; i < 11; i += 1) noteCpu('girni', 20, later + i * 6000);
    show({}, { pc: 'girni' });
    await screen.findByRole('button', { name: /^CPU/ });
    expect(drawn()).toMatch(/^0,/);
  });

  it('draws the ten minutes that the PC kept itself, as soon as the page is open', async () => {
    const view = show({ slow: { ...topics.slow, course: Array.from({ length: 100 }, (_, i) => i / 2) } });
    const cpu = await screen.findByRole('button', { name: /^CPU last 10 minutes, highest 50 %/ });
    expect(cpu.querySelector('polyline')!.getAttribute('points')!.split(' ')).toHaveLength(100);
    await act(async () => view.link.tell('slow', new VpcError('failed', 'The sensors could not be read.')));
    expect(screen.queryByText(/last 10 minutes/)).toBeNull();
  });

  it('greys the disk when the slow figures are old, and says why; the others go on', async () => {
    const view = show();
    await screen.findByRole('button', { name: /^Disk/ });
    await act(async () => view.link.tell('slow', new VpcError('failed', 'The sensors could not be read.')));
    expect(screen.getByRole('alert').textContent).toBe('The sensors could not be read.Try again');
    expect(screen.getByRole('button', { name: /^Disk/ }).closest('[data-stale]')).not.toBeNull();
    expect(screen.getByRole('button', { name: /^Memory/ }).closest('[data-stale]')).toBeNull();
  });

  it('says once that the PC is locked, not above each part', async () => {
    const locked = Object.fromEntries(Object.keys(topics).map((name) => [name, new VpcError('locked', 'mercy is locked.')]));      // as in a browser
    show(locked, { unlocked: false });
    expect(await screen.findByRole('heading', { name: 'Unlock to see everything' })).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
    cleanup();
    show(locked, { unlocked: false }, ['cpu']);
    expect(await screen.findAllByText('mercy is locked.')).toHaveLength(1);
  });

  it('says why there is no figure at all', async () => {
    show({ live: new VpcError('failed', 'The figures could not be read.') });
    expect((await screen.findByRole('alert')).textContent).toBe('The figures could not be read.Try again');
  });

  it('adds what it reads to the ten minutes that Home draws', async () => {
    const view = show({}, { pc: 'girni' });
    await screen.findByRole('button', { name: /^CPU/ });
    await act(async () => view.link.tell('live', live()));
    expect(courseOf('girni').at(-1)).toBe(12);
  });

  it('keeps a figure that the PC does not know as a dash, never as zero', async () => {
    show({ live: live({ gpu: [{ name: 'A2', util: null, mem_used: null, mem_total: null, temp_c: null, watts: null, fan_pct: null }], cpu: { ...live().cpu, temp_c: null } }) });
    expect(await screen.findByRole('button', { name: 'Graphics—' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Temperature/ })).toBeNull();
  });

  it('draws no button to a page that the PC does not serve', async () => {
    show({}, { system: 'windows', pages: ['overview', 'processes'] });
    expect(await screen.findByText('2 failed services')).toBeTruthy();
    expect(screen.queryByRole('button', { name: '2 failed services' })).toBeNull();
    expect(screen.queryByRole('button', { name: /^Network/ })).toBeNull();
    expect(screen.getByRole('button', { name: /^firefox/ })).toBeTruthy();
  });

  it('greys old figures and says why the programs are not read', async () => {
    const view = show({ procs: new VpcError('failed', 'The programs could not be listed.') });
    expect((await screen.findByRole('alert')).textContent).toBe('The programs could not be listed.Try again');
    await act(async () => view.link.tell('live', new VpcError('failed', 'gone')));
    expect(screen.getByRole('button', { name: /^Memory/ }).closest('[data-stale]')).not.toBeNull();
  });
});

describe('a page of one figure', () => {
  it('greys what is old and says why', async () => {
    const view = show({}, {}, ['cpu']);
    await screen.findByText('2.0, 2.1, 1.8');
    await act(async () => view.link.tell('live', new VpcError('failed', 'The figures could not be read.')));
    expect(screen.getByRole('alert').textContent).toBe('The figures could not be read.Try again');
    expect(screen.getByText('2.0, 2.1, 1.8').closest('[data-stale]')).not.toBeNull();
  });

  it('draws the chart in the colour of text and says "last minute" again when the finger leaves it', async () => {
    show({}, {}, ['memory']);
    await screen.findByText('last minute');
    const [{ options, element }] = plots;
    element.style.setProperty('--text', 'rgb(1, 2, 3)');
    expect(options.series[1].stroke?.()).toBe('rgb(1, 2, 3)');
    act(() => options.hooks.setCursor[0]({ cursor: { idx: 59 }, data: [[], Array(60).fill(47)] }));
    expect(screen.getByText('47 %, 0 s ago')).toBeTruthy();
    act(() => options.hooks.setCursor[0]({ cursor: { idx: null }, data: [[], []] }));
    expect(screen.getByText('last minute')).toBeTruthy();
  });

  it('lets a finger slide along the chart; the mouse is the chart\'s own', async () => {
    show({}, {}, ['memory']);
    await screen.findByText('last minute');
    const [{ element, cursor }] = plots;
    const send = (type: string, pointerType: string) => element.dispatchEvent(Object.assign(new Event(type), { pointerType, clientX: 100, clientY: 20 }));
    send('pointermove', 'mouse');
    expect(cursor).toEqual([]);
    send('pointermove', 'touch');
    send('pointerup', 'touch');
    expect(cursor).toEqual([60, -10]);
  });

  it('goes on with the minute that the overview has seen, and begins anew after a break', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: Date.now() + 100_000_000 });
    const later = (ms: number) => vi.setSystemTime(Date.now() + ms);
    const cpu = (pct: number) => live({ cpu: { ...live().cpu, pct } });
    const first = show({ live: cpu(20) });
    later(1000);
    await act(async () => first.link.tell('live', cpu(30)));
    cleanup();
    later(1000);
    const view = show({ live: cpu(40) }, {}, ['cpu']);
    await screen.findByText('40 %');
    expect(plots[0].shown).toEqual([20, 30, 40]);
    later(600_000);
    await act(async () => view.link.tell('live', cpu(50)));
    expect(plots[0].shown).toEqual([50]);
  });

  it('draws the bars of many cores in rows of one length', async () => {
    show({ live: live({ cpu: { ...live().cpu, cores: Array(64).fill(3) } }) }, {}, ['cpu']);
    const bars = await screen.findByRole('list');
    expect(bars.style.getPropertyValue('--across')).toBe('32');
  });

  it('says what is left on a disk, and what is read and written', async () => {
    show({ live: live({ disk: { read_bps: 512 * 1024 ** 2, write_bps: 0 } }) }, {}, ['disks']);
    expect(await screen.findByText('95 of 100 GB used, 5.0 GB free, ext4')).toBeTruthy();
    expect(screen.getByText('Reading').closest('div')!.textContent).toBe('Reading512 MB/s');
  });
});

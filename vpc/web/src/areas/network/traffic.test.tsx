import { act, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { QuickGrid, VpcError } from '../../core/index.ts';
import { askedText, renderArea, sayYes } from '../../core/testing.tsx';
import { FirewallPage } from './FirewallPage.tsx';
import areas from './index.tsx';
import { PortsPage } from './PortsPage.tsx';
import { SpeedPage } from './SpeedPage.tsx';
import { device, flip, hold, last, mercy, press, savedList, type } from './testing.ts';
import { UsagePage } from './UsagePage.tsx';
import { shared } from './words.ts';

const firewall = (over: object = {}) => ({
  active: false, default_in: 'deny', ssh_allowed: true, rules: [{ op: 'allow', port: 22, proto: 'tcp', from: '' }, { op: 'allow', port: '5900:5903', proto: 'tcp', from: '' }],
  would_close: [{ port: 3000, proto: 'tcp', process: 'node' }, { port: 11434, proto: 'tcp', process: 'ollama' }], ...over,
});
const result = { time: 1_800_000_000, iface: 'wlp13s0', link: 'Wi-Fi 2.4 GHz, 130 Mbit/s', colo: 'MAA', idle_ms: 19.4, jitter_ms: 1.2, loss_pct: 0, down_mbps: 72.4, up_mbps: 50, loaded_down_ms: 80, loaded_up_ms: null, bytes_down: 90_000_000, bytes_up: 70_000_000 };

describe('the page Firewall', () => {
  const show = (data = firewall()) => renderArea(<FirewallPage />, { act: (id) => (id === 'net.firewall.status' ? data : true) });

  it('lists what would close in the question before it goes on, each with Allow', async () => {
    const view = show();
    await press('Allow 3000/tcp');
    await sayYes();
    await vi.waitFor(() => expect(view.link.ran.find((r) => r.id === 'net.firewall.rule')).toMatchObject({ args: { op: 'allow', port: 3000, proto: 'tcp' } }));
    await flip('Firewall');
    expect(await askedText()).toMatch(/Turn on the firewall on mercy\? Other PCs then no longer reach these ports\./);
    expect(within(document.querySelector('dialog[open]:not([data-closing])')!).getAllByRole('listitem').map((one) => one.textContent)).toEqual(['3000/tcpnode', '11434/tcpollama']);
    await hold();
    await vi.waitFor(() => expect(view.link.ran.find((r) => r.id === 'net.firewall.enable')).toMatchObject({ args: { on: true }, signed: true }));
    expect(screen.getByText('Ports that Docker publishes are not blocked by this firewall.')).toBeTruthy();
  });

  it('cannot be switched on without the rule for SSH', async () => {
    show(firewall({ ssh_allowed: false, rules: [] }));
    expect((await screen.findByRole('switch', { name: 'Firewall' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/First allow port 22/)).toBeTruthy();
  });

  it('deletes a plain rule and leaves a range to the PC, and adds one with its source', async () => {
    const view = show();
    await press('Delete Allow 22/tcp');
    await sayYes();
    await vi.waitFor(() => expect(view.link.ran.find((r) => r.id === 'net.firewall.rule')).toMatchObject({ args: { op: 'delete', port: 22, proto: 'tcp' } }));
    expect(screen.queryByRole('button', { name: /Delete Allow 5900/ })).toBeNull();
    expect(screen.getByText(/change this one on the PC/)).toBeTruthy();
    type('Port', '8080');
    type(/Only from/, '192.168.1.0/24');
    await press('Allow');
    await sayYes();
    await vi.waitFor(() => expect(view.link.ran.filter((r) => r.id === 'net.firewall.rule').at(-1)).toMatchObject({ args: { op: 'allow', port: 8080, proto: 'tcp', from: '192.168.1.0/24' } }));
  });

  it('deletes a rule that has no protocol, and sends none', async () => {
    const view = show(firewall({ rules: [{ op: 'allow', port: 80, proto: '', from: '' }] }));
    await press('Delete Allow 80');
    expect(await askedText()).toMatch(/^Delete this rule on mercy\? /);
    expect(within(document.querySelector('dialog[open]:not([data-closing])')!).getAllByRole('listitem').map((one) => one.textContent)).toEqual(['Allow 80from anywhere']);
    await sayYes();
    await vi.waitFor(() => expect(view.link.ran.find((r) => r.id === 'net.firewall.rule')?.args).toStrictEqual({ op: 'delete', port: 80 }));
  });

  it('shows the PC\'s reason when the rules cannot be read', async () => {
    renderArea(<FirewallPage />, { act: () => { throw new VpcError('failed', 'The firewall does not say how it is.'); } });
    expect(await screen.findByText('The firewall does not say how it is.')).toBeTruthy();
  });
});

describe('the page Ports', () => {
  const acts = (id: string) => (id === 'net.ports' ? { rows: [{ proto: 'tcp', addr: '0.0.0.0', port: 3000, process: 'node', pid: 7, user: 'docketrun' }] }
    : id === 'net.ping' ? { host: '1.1.1.1', sent: 5, received: 5, loss_pct: 0, avg_ms: 19.4, min_ms: 18, max_ms: 20 } : true);

  it('shows the programs that listen, what containers publish, and pings', async () => {
    const view = renderArea(<PortsPage />, { act: acts, caps: { docker: true }, topics: { containers: { rows: [
      { id: 'c1', name: 'cvat_server', ports: ['0.0.0.0:8080->80/tcp', '9000/tcp'] }, { id: 'c2', name: 'hidden', ports: ['5432/tcp'] }] } } });
    expect(await screen.findByText('node')).toBeTruthy();
    expect(screen.getByText('0.0.0.0:8080→80/tcp')).toBeTruthy();                          // "->" broke in two at the end of a line
    expect(screen.queryByText('hidden')).toBeNull();
    type('Name or address', ' 1.1.1.1 ');
    await press('Ping');
    expect(await screen.findByText('1.1.1.1: 5 of 5 answered, 19.4 ms on average.')).toBeTruthy();
    expect(last(view)).toMatchObject({ id: 'net.ping', args: { host: '1.1.1.1' } });
  });

  it('asks Docker nothing where there is none', async () => {
    renderArea(<PortsPage />, { act: acts, caps: { docker: false } });
    await screen.findByText('node');
    expect(screen.queryByText('Published by containers')).toBeNull();
  });
});

describe('the page Usage', () => {
  const use = { apps: [{ name: 'chrome', kind: 'process', up_bps: 1024, down_bps: 2048, sockets: 8 }, { name: 'cvat_server', kind: 'container', up_bps: 0, down_bps: 10, sockets: 0 }], other: { up_bps: 5, down_bps: 6 } };
  const history = { since: new Date(2026, 11, 24).getTime() / 1000, rows: [{ start: new Date(2026, 11, 24).getTime() / 1000, rx: 1024 ** 3, tx: 1024 ** 2 }] };

  it('shows rates, programs, containers and other, and the history with the day it began', async () => {
    const view = renderArea(<UsagePage />, { act: (id) => (id === 'net.history' ? history : true), topics: { net: mercy(), netuse: use, net_saved: savedList() } });
    expect(await screen.findByText('chrome')).toBeTruthy();
    expect(screen.getByText('chrome').closest('[class]')!.parentElement!.textContent).toContain('down 2.0 KB/s, up 1.0 KB/s');
    expect(screen.getByText('cvat_server')).toBeTruthy();
    expect(screen.getByText('Other (UDP, short connections)')).toBeTruthy();
    expect(await screen.findByText('Counted since 24 December.')).toBeTruthy();
    expect(screen.getByText('down 1.0 GB, up 1.0 MB')).toBeTruthy();
    expect(view.link.ran.find((r) => r.id === 'net.history')!.args).toEqual({ iface: 'wlp13s0', period: 'day' });
  });
});

describe('the page Speed test', () => {
  const acts = (id: string) => (id === 'speed.history' ? { rows: [result] } : true);
  const show = (state: object, other: object = { phase: 'idle', mbps: 0, bytes: 0 }, options: Parameters<typeof renderArea>[1] = {}) => {
    const view = renderArea(<SpeedPage />, { act: acts, topics: { speed: state }, ...options });
    act(() => view.links.girni.tell('speed', other));
    return view;
  };
  const idle = { phase: 'idle', mbps: 0, bytes: 0 };

  it('says what a test will use, runs it, and shows every figure of the last one', async () => {
    const view = show(idle);
    expect(await screen.findByText('A test uses about 160 MB.')).toBeTruthy();
    expect(screen.getByText('72.4 Mbit/s')).toBeTruthy();
    expect(screen.getByText('Wi-Fi 2.4 GHz, 130 Mbit/s')).toBeTruthy();
    await press('Run');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'speed.run' }));
  });

  it('asks on a PC that others use, with the amount', async () => {
    const view = renderArea(<SpeedPage />, { pc: 'girni', act: acts, topics: { speed: idle } });
    await screen.findByText('A test uses about 160 MB.');
    await press('Run');
    expect(await askedText()).toMatch(/^Run a speed test on girni\? .*uses about 160 MB and fills the line/);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'speed.run' }));
  });

  it('says before a run that the line is in use, and after it what else took a part', async () => {
    const busyLink = mercy({ devices: [device({ rx_bps: 1_250_000, tx_bps: 0 })] });        // 10 Mbit/s coming in
    const taken = { ...result, other_down_mbps: 20, other_up_mbps: 1 };
    renderArea(<SpeedPage />, { act: (id) => (id === 'speed.history' ? { rows: [taken, { ...taken, time: 1 }] } : true), topics: { speed: idle, net: busyLink } });
    expect(await screen.findByText(/mercy is using its line now \(10 Mbit\/s down, 0 up\)/)).toBeTruthy();
    expect(await screen.findByText(/· the line was in use$/)).toBeTruthy();                // the earlier run says it too; it comes with the history, after the topics
    expect(screen.getByText(/used the line during this test \(20 Mbit\/s down\)/)).toBeTruthy();
    expect(screen.getByText(/Other devices on the same line take their share too\./)).toBeTruthy();
  });

  it('says nothing about other traffic that is too small to matter', async () => {
    renderArea(<SpeedPage />, { act: (id) => (id === 'speed.history' ? { rows: [{ ...result, other_down_mbps: 3, other_up_mbps: 0.4 }] } : true), topics: { speed: idle, net: mercy() } });
    await screen.findByText('72.4 Mbit/s');
    expect(screen.queryByText(/using its line|used the line/)).toBeNull();
    expect(shared({ ...result, other_down_mbps: null })).toBeNull();
    expect(shared({ ...result, down_mbps: 10, up_mbps: 10, other_down_mbps: 3, other_up_mbps: 4 })).toBe('3 Mbit/s down and 4 Mbit/s up');
  });

  it('greys Run while the other PC tests the same line', async () => {
    show(idle, { phase: 'down', mbps: 100, bytes: 5 });
    expect(await screen.findByText('girni is testing the same line.')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Run' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('shows the phase, the figure and a graph of the direction that runs, begun anew for the next one', async () => {
    const view = show({ phase: 'down', mbps: 90, bytes: 1_000_000 });
    expect(await screen.findByText('Download')).toBeTruthy();
    expect(screen.queryByRole('img', { name: 'Download speed so far' })).toBeNull();         // one figure is no line yet
    act(() => view.link.tell('speed', { phase: 'down', mbps: 120, bytes: 9_000_000 }));
    expect(screen.getByRole('img', { name: 'Download speed so far' })).toBeTruthy();
    act(() => view.link.tell('speed', { phase: 'up', mbps: 41.2, bytes: 20_000_000 }));
    expect(screen.getByText('41.2 Mbit/s')).toBeTruthy();
    expect(screen.getByText('19 MB used so far')).toBeTruthy();
    expect(screen.queryByRole('img', { name: 'Upload speed so far' })).toBeNull();
  });
});

describe('the quick switch Wi-Fi', () => {
  const grid = (net = mercy(), pc = 'mercy') => renderArea(<QuickGrid where="overview" />, { pc, areas, topics: { net } });

  it('has its place in the grid, on Home only for a PC that is not shared', () => {
    const quick = areas.flatMap((a) => a.quick ?? []);
    expect(quick.map((q) => [q.order, q.home, q.needs])).toEqual([[10, 'own', ['wifi']]]);
  });

  it('turns it off with a question where a cable carries the link too, and opens the page where it is the only one', async () => {
    const view = grid(mercy({ devices: [device(), device({ iface: 'enp12s0', type: 'ethernet' })] }));
    await press(/^Wi-Fi60 sHome/);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.radio', args: { on: false } }));
  });

  it('does not switch off the only link', async () => {
    const view = grid();
    await press(/^Wi-FiHome/);
    expect(view.link.ran).toEqual([]);
  });

  it('is absent on a PC without Wi-Fi', () => {
    grid(mercy(), 'girni');
    expect(screen.queryByText('Wi-Fi')).toBeNull();
  });
});

describe('words of the system of a PC', () => {
  it('no network page says a word that only fits Ubuntu', async () => {
    for (const area of areas) {
      const view = renderArea(<area.Page rest={[]} />, { system: 'windows', act: (id) => (id === 'net.firewall.status' ? firewall() : id === 'net.ports' ? { rows: [] } : id === 'speed.history' ? { rows: [] } : id === 'net.history' ? { since: null, rows: [] } : true),
        topics: { net: mercy(), wifi: { rows: [] }, net_saved: savedList(), netuse: { apps: [], other: { up_bps: 0, down_bps: 0 } }, speed: { phase: 'idle', mbps: 0, bytes: 0 } } });
      await screen.findAllByRole('heading', { level: 1 });
      expect(view.container.textContent, area.id).not.toMatch(/\b(root|terminal|sudo|Super|ufw)\b|\/etc|\/home/i);
      view.unmount();
    }
  });
});

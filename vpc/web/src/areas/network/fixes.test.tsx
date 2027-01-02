import { act, fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea, sayYes } from '../../core/testing.tsx';
import { CablePage } from './CablePage.tsx';
import { FirewallPage } from './FirewallPage.tsx';
import { PortsPage } from './PortsPage.tsx';
import { SpeedPage } from './SpeedPage.tsx';
import { device, mercy, networks, press, savedList } from './testing.ts';
import { UsagePage } from './UsagePage.tsx';
import { WifiPage } from './WifiPage.tsx';

const firewall = (over: object = {}) => ({ active: false, default_in: 'deny', ssh_allowed: true, rules: [], would_close: [], ...over });
const change = (state: 'applying' | 'pending') => ({ id: 'c1', kind: 'rev' as const, what: 'Firewall on', net: false, seconds_left: 60, state, endsAt: Date.now() + 60_000 });
const lost = () => new VpcError('offline', 'girni is not connected.');

describe('what a query shows', () => {
  it('is asked again at every step of a change, also while the change waits for Keep', async () => {
    let asked = 0;
    const view = renderArea(<FirewallPage />, { act: (id) => (id === 'net.firewall.status' ? firewall({ active: ++asked > 2 }) : true) });
    const knob = await screen.findByRole('switch', { name: 'Firewall' });
    act(() => view.link.set({ changes: [change('applying')] }));
    await vi.waitFor(() => expect(asked).toBe(2));
    act(() => view.link.set({ changes: [change('pending')] }));
    await vi.waitFor(() => expect(knob.getAttribute('aria-checked')).toBe('true'));
  });

  it('says why the PC could not read it again, above the values that are still there', async () => {
    let asked = 0;
    const view = renderArea(<FirewallPage />, {
      act: () => { if (++asked > 1) throw new VpcError('failed', 'ufw is locked by another program.'); return firewall(); },
    });
    await screen.findByRole('switch', { name: 'Firewall' });
    act(() => view.link.set({ changes: [change('applying')] }));
    expect(await screen.findByText('ufw is locked by another program.')).toBeTruthy();
    expect(screen.getByRole('switch', { name: 'Firewall' })).toBeTruthy();
  });

  it('never shows the days under the hours while the hours are on their way', async () => {
    const days = { since: null, rows: [{ start: 1_800_000_000, rx: 1024 ** 3, tx: 1024 }] };
    renderArea(<UsagePage />, {
      act: (id, args) => (id !== 'net.history' ? true : args.period === 'day' ? days : new Promise(() => {})),
      topics: { net: mercy(), netuse: { apps: [], other: { up_bps: 0, down_bps: 0 } } },
    });
    await screen.findByText(/down 1\.0 GB/);
    fireEvent.click(screen.getByRole('tab', { name: 'Hours' }));
    expect(screen.queryByText(/down 1\.0 GB/)).toBeNull();
  });

  it('explains the lines only once a line is drawn', async () => {
    const view = renderArea(<UsagePage />, {
      act: () => ({ since: null, rows: [] }),
      topics: { net: mercy(), netuse: { apps: [], other: { up_bps: 0, down_bps: 0 } } },
    });
    await screen.findByText('Nothing is counted yet.');
    expect(screen.queryByText(/Each line shows/)).toBeNull();
    act(() => view.link.tell('net', mercy()));
    expect(screen.getByText(/Each line shows/)).toBeTruthy();
  });

  it('asks no history for a port that is not counted', async () => {
    const view = renderArea(<UsagePage />, {
      act: (id) => (id === 'net.history' ? { since: null, rows: [] } : true),
      topics: { net: mercy({ devices: [device(), device({ iface: 'wg0', type: 'wireguard', uplink: false })] }) },
    });
    await screen.findByText('Nothing is counted yet.');
    expect(screen.queryByRole('button', { name: /^Port/ })).toBeNull();
    expect(view.link.ran.find((r) => r.id === 'net.history')!.args.iface).toBe('wlp13s0');
  });
});

describe('a locked PC', () => {
  it('is said once on the page of the ports', async () => {
    renderArea(<PortsPage />, { unlocked: false, caps: { docker: true }, topics: { net: mercy(), containers: { rows: [] } } });
    await screen.findByText(/is locked\./);
    await act(() => new Promise((done) => setTimeout(done, 50)));
    expect(screen.getAllByText(/is locked\./)).toHaveLength(1);
  });
});

describe('what is old', () => {
  it('does not say that a PC is silent which has just answered with an error', async () => {
    const view = renderArea(<CablePage />, { topics: { net: mercy() } });
    await screen.findByText('enp12s0');
    act(() => view.link.tell('net', new VpcError('failed', 'NetworkManager does not answer.')));
    expect(screen.getByText('These values are old.')).toBeTruthy();
    expect(screen.getByText('NetworkManager does not answer.')).toBeTruthy();
    expect(screen.queryByText(/is not answering/)).toBeNull();
  });

  it('forgets the address outside when the address of the port changes', async () => {
    const view = renderArea(<CablePage />, { act: () => ({ ip: '203.0.113.7', colo: null }), topics: { net: mercy() } });
    await press('Show');
    expect(await screen.findByText('203.0.113.7')).toBeTruthy();
    act(() => view.link.tell('net', mercy({ devices: [device({ ip4: '10.0.0.2/24' })] })));
    expect(screen.queryByText('203.0.113.7')).toBeNull();
    expect(screen.getByRole('button', { name: 'Show' })).toBeTruthy();
  });

  it('lets Run be pressed again when the other PC was lost in the middle of its test', async () => {
    const view = renderArea(<SpeedPage />, { act: (id) => (id === 'speed.history' ? { rows: [] } : true), topics: { speed: { phase: 'idle', mbps: 0, bytes: 0 } } });
    const run = await screen.findByRole('button', { name: 'Run' }) as HTMLButtonElement;
    act(() => view.links.girni.tell('speed', { phase: 'down', mbps: 50, bytes: 1 }));
    expect(run.disabled).toBe(true);
    act(() => view.links.girni.tell('speed', lost()));
    expect(run.disabled).toBe(false);
  });
});

describe('the page Wi-Fi, more', () => {
  const rows = [...networks.rows, { ssid: 'Corp', ssid_b64: 'Q29ycA', signal: 80, security: 'WPA2 802.1X', freq: 5180, saved_uuid: 'u-corp', active: false }];
  const show = (saved = savedList()) => renderArea(<WifiPage />, { topics: { net: mercy(), wifi: { rows }, net_saved: saved } });

  it('connects a saved network with a user and a certificate, and draws how strong each one is', async () => {
    const view = show();
    expect((await screen.findByRole('button', { name: /^Open Net/ })).querySelector('svg')).toBeTruthy();
    await press(/^Corp/);
    await sayYes();
    await vi.waitFor(() => expect(view.link.ran.at(-1)).toMatchObject({ id: 'net.wifi.connect', args: { uuid: 'u-corp' } }));
  });

  it('says that the search runs, for the list comes later', async () => {
    show();
    await press('Scan');
    expect(await screen.findByText(/Looking around/)).toBeTruthy();
  });

  it('offers a priority only for a network that is joined by itself', async () => {
    const saved = savedList();
    saved.rows = saved.rows.map((r) => (r.uuid === 'u-home' ? { ...r, autoconnect: false } : r));
    show(saved);
    await press(/^Home.*In use/);
    const sheet = within(screen.getByRole('dialog', { name: 'Home' }));
    expect(sheet.getByRole('switch', { name: 'Join by itself' })).toBeTruthy();
    expect(sheet.queryByText('Priority')).toBeNull();
  });
});

import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { askedText, renderArea, sayYes } from '../../core/testing.tsx';
import { AddressesPage } from './AddressesPage.tsx';
import { CablePage } from './CablePage.tsx';
import { FirewallPage } from './FirewallPage.tsx';
import { HotspotPage } from './HotspotPage.tsx';
import { PortsPage } from './PortsPage.tsx';
import { ProxyPage } from './ProxyPage.tsx';
import { device, flip, last, mercy, networks, press, savedList, type } from './testing.ts';
import { VpnPage } from './VpnPage.tsx';
import { WifiPage } from './WifiPage.tsx';

const settle = () => act(() => new Promise((done) => { setTimeout(done, 30); }));
const busy = (role: 'switch' | 'button', name: string) => screen.getByRole(role, { name }).getAttribute('aria-busy') === 'true';
const office = (over = {}) => device({ iface: 'enp12s0', type: 'ethernet', connection: 'Office', uuid: 'u-wired', ...over });
const cabled = (over = {}) => mercy({ devices: [device(), office()], ...over });

describe('a control works until the PC shows the new value', () => {
  it('a profile of a VPN and WARP', async () => {
    const view = renderArea(<VpnPage />, { caps: { warp: true }, topics: { net: mercy(), net_saved: savedList() } });
    await flip('VPN office-vpn');
    await sayYes();
    await flip('Cloudflare WARP');
    await sayYes();
    await settle();
    expect([busy('switch', 'VPN office-vpn'), busy('switch', 'Cloudflare WARP')]).toEqual([true, true]);
    act(() => view.link.tell('net', mercy({ warp: 'connected' })));
    const list = savedList();
    act(() => view.link.tell('net_saved', { ...list, rows: list.rows.map((r) => (r.uuid === 'u-vpn' ? { ...r, active: true } : r)) }));
    await waitFor(() => expect([busy('switch', 'VPN office-vpn'), busy('switch', 'Cloudflare WARP')]).toEqual([false, false]));
  });

  it('a cable port', async () => {
    const port = renderArea(<CablePage />, { topics: { net: cabled() } });
    await press('Disconnect enp12s0');
    await sayYes();
    await settle();
    expect(busy('button', 'Disconnect enp12s0')).toBe(true);
    act(() => port.link.tell('net', mercy({ devices: [device(), office({ uuid: null, state: 'disconnected' })] })));
    await waitFor(() => expect(busy('button', 'Connect enp12s0')).toBe(false));
  });

  it('the Wi-Fi card', async () => {
    const card = renderArea(<WifiPage />, { topics: { net: cabled(), wifi: networks, net_saved: savedList() } });
    await flip('Wi-Fi');
    await sayYes();
    await settle();
    expect(busy('switch', 'Wi-Fi')).toBe(true);
    act(() => card.link.tell('net', cabled({ wifi: { ...mercy().wifi!, enabled: false } })));
    await waitFor(() => expect(busy('switch', 'Wi-Fi')).toBe(false));
  });

  it('a hotspot', async () => {
    const spot = renderArea(<HotspotPage />, { topics: { net: cabled() } });
    await screen.findByLabelText('Password (at least 8)');
    type('Password (at least 8)', 'abcdefgh');
    await press('Start the hotspot');
    await sayYes();
    await settle();
    expect(busy('button', 'Start the hotspot')).toBe(true);
    act(() => spot.link.tell('net', cabled({ hotspot: { active: true, ssid: 'mercy-hotspot' } })));
    expect(await screen.findByRole('button', { name: 'Stop' })).toBeTruthy();
  });

  it('the kind of a proxy, which is asked for once, and its address without the space of a phone keyboard', async () => {
    const proxy = (over: object) => mercy({ proxy: { mode: 'manual', http: 'old:1', https: '', socks: '', url: '', ...over } });
    const view = renderArea(<ProxyPage />, { topics: { net: proxy({ mode: 'none' }) } });
    const tab = await screen.findByRole('tab', { name: 'Manual' });
    fireEvent.click(tab);
    await settle();
    fireEvent.click(screen.getByRole('tab', { name: 'Automatic' }));
    await settle();
    expect(tab.textContent).toBe('');                                  // the ring stands in place of the word
    expect(view.link.ran.map((r) => r.args)).toEqual([{ mode: 'manual' }]);
    act(() => view.link.tell('net', proxy({})));
    await waitFor(() => expect(tab.textContent).toBe('Manual'));
    type('HTTP (name:port)', 'new.lan:3128 ');
    await press('Save');
    await settle();
    expect(last(view)).toMatchObject({ args: { mode: 'manual', http: 'new.lan:3128' } });
    expect((screen.getByLabelText('HTTP (name:port)') as HTMLInputElement).value).toBe('new.lan:3128 ');
    act(() => view.link.tell('net', proxy({ http: 'new.lan:3128' })));
    await waitFor(() => expect((screen.getByLabelText('HTTP (name:port)') as HTMLInputElement).value).toBe('new.lan:3128'));
  });

  it('IPv6 and a name that is removed', async () => {
    renderArea(<AddressesPage />, { topics: { net: mercy(), net_saved: savedList() } });
    await flip('IPv6 of Home');
    await press('Remove nas');
    await sayYes();
    await settle();
    expect([busy('switch', 'IPv6 of Home'), busy('button', 'Remove nas')]).toEqual([true, true]);
  });

  it('a network that is forgotten: its sheet closes when it is gone', async () => {
    const view = renderArea(<WifiPage />, { topics: { net: mercy(), wifi: { rows: [] },net_saved: savedList() } });
    await press(/^<img.*Joined by itself/);
    await press('Forget');
    await sayYes();
    await settle();
    expect(busy('button', 'Forget')).toBe(true);
    const list = savedList();
    act(() => view.link.tell('net_saved', { ...list, rows: list.rows.filter((r) => r.uuid !== 'u-cafe') }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Forget' })).toBeNull());
  });

  it('and gives up after ten seconds, so that it can be pressed again', async () => {
    const view = renderArea(<CablePage />, { topics: { net: cabled() } });
    await screen.findByRole('button', { name: 'Disconnect enp12s0' });
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    try {
      fireEvent.click(screen.getByRole('button', { name: 'Disconnect enp12s0' }));
      await act(() => vi.advanceTimersByTimeAsync(300));
      await act(async () => { fireEvent.click(document.querySelector('dialog[open] [data-answer]')!); });
      await act(() => vi.advanceTimersByTimeAsync(9_000));
      expect(last(view)).toMatchObject({ id: 'net.device.set' });
      expect(busy('button', 'Disconnect enp12s0')).toBe(true);
      await act(() => vi.advanceTimersByTimeAsync(2_000));
      expect(busy('button', 'Disconnect enp12s0')).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe('a PC with very much of something', () => {
  const many = Array.from({ length: 170 }, (_, i) => ({ port: 3000 + i, proto: 'tcp', process: `app${i}` }));

  it('names some ports in the question and says how many more there are, and shows all of them on tap', async () => {
    const data = { active: false, default_in: 'deny', ssh_allowed: true, rules: [], would_close: many };
    renderArea(<FirewallPage />, { act: (id) => (id === 'net.firewall.status' ? data : true) });
    expect(await screen.findAllByRole('button', { name: /^Allow \d/ })).toHaveLength(8);
    await flip('Firewall');
    expect(await askedText()).toContain('no longer reach these ports and 162 more.');
    expect(within(document.querySelector('dialog[open]')!).getAllByRole('listitem').at(-1)!.textContent).toBe('3007/tcpapp7');
    fireEvent.click(within(document.querySelector('dialog[open]')!).getByRole('button', { name: 'Cancel' }));
    await press('Show all 170');
    expect(screen.getAllByRole('button', { name: /^Allow \d/ })).toHaveLength(170);
  });

  it('keeps Ping within reach below the ports, which stand by number', async () => {
    const rows = [...many].reverse().map((one) => ({ ...one, addr: '0.0.0.0', pid: 1, user: 'root' }));
    renderArea(<PortsPage />, { act: () => ({ rows }), caps: { docker: false } });
    await screen.findByText('3000/tcp');
    expect(screen.getAllByText(/^\d+\/tcp$/).map((cell) => cell.textContent)).toEqual(many.slice(0, 12).map((one) => `${one.port}/tcp`));
    expect(screen.getByRole('button', { name: 'Show all 170' })).toBeTruthy();
  });

  it('brings the answer of a ping into view, which is the last line of the page', async () => {
    const brought: Element[] = [];
    const look = vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function (this: Element) { brought.push(this); });
    renderArea(<PortsPage />, { caps: { docker: false }, act: (id) => (id === 'net.ping' ? { host: 'nas', sent: 5, received: 0, loss_pct: 100, avg_ms: null } : { rows: [] }) });
    type('Name or address', 'nas');
    await press('Ping');
    const answer = await screen.findByText('nas: 0 of 5 answered.');
    expect(brought).toContain(answer);
    look.mockRestore();
  });

  it('keeps the form of the hosts file and the saved networks within reach', async () => {
    const hosts = Array.from({ length: 40 }, (_, i) => ({ ip: '10.0.0.9', name: `box${i}` }));
    const page = renderArea(<AddressesPage />, { topics: { net: mercy(), net_saved: { ...savedList(), hosts, hosts_more: 1 } } });
    expect(await screen.findAllByRole('button', { name: /^Remove box/ })).toHaveLength(12);
    expect(screen.getByText('One more entry is not shown.')).toBeTruthy();
    page.unmount();
    const rows = Array.from({ length: 43 }, (_, i) => ({ ssid: `net${i}`, ssid_b64: `n${i}`, signal: 90 - i, security: 'WPA2', freq: 2412, saved_uuid: null, active: false }));
    renderArea(<WifiPage />, { topics: { net: mercy(), wifi: { rows }, net_saved: savedList() } });
    expect(await screen.findAllByRole('button', { name: /^net\d/ })).toHaveLength(12);
    await press('Show all 43');
    expect(screen.getAllByRole('button', { name: /^net\d/ })).toHaveLength(43);
  });
});

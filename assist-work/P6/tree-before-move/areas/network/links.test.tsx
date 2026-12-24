import { fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { AddressesPage } from './AddressesPage.tsx';
import { CablePage } from './CablePage.tsx';
import { HotspotPage } from './HotspotPage.tsx';
import { ProxyPage } from './ProxyPage.tsx';
import { device, flip, girni, hold, last, mercy, press, savedList, type } from './testing.ts';
import { VpnPage } from './VpnPage.tsx';

const acts = (id: string) => (id === 'net.public_ip' ? { ip: '203.0.113.7', colo: 'MAA' } : true);
const show = (Page: () => React.ReactNode, net = mercy(), options: Parameters<typeof renderArea>[1] = {}) =>
  renderArea(<Page />, { act: acts, topics: { net, net_saved: savedList() }, ...options });
const cabled = () => mercy({ devices: [device(), device({ iface: 'enp12s0', type: 'ethernet', state: 'connected', connection: 'Office', uuid: 'u-wired', uplink: true })] });

describe('the strip above the network pages', () => {
  it('names the link, its address and the internet, and asks the address outside only on tap', async () => {
    const view = show(CablePage);
    expect(await screen.findByText('192.168.29.12/24 · Internet works')).toBeTruthy();
    expect(view.link.ran).toEqual([]);
    await press('Show');
    expect(await screen.findByText('203.0.113.7 (MAA)')).toBeTruthy();
    expect(last(view)).toBeUndefined();
    expect(view.link.ran.map((r) => r.id)).toEqual(['net.public_ip']);
  });

  it('says that the figures are old while the PC does not answer', async () => {
    const view = show(CablePage);
    await screen.findByText('enp12s0');
    view.link.tell('net', Object.assign(new Error('gone'), { code: 'offline', msg: 'mercy is not connected.' }));
    expect(await screen.findByText(/These values are old/)).toBeTruthy();
  });
});

describe('the page Cable ports', () => {
  it('says there is no cable and offers nothing for it, and turns a port on and off with a question', async () => {
    const view = show(CablePage, cabled());
    await press('Disconnect enp12s0');
    expect(await screen.findByText(/Turn the port enp12s0 off on mercy\?/)).toBeTruthy();
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.device.set', args: { iface: 'enp12s0', up: false }, signed: true }));
  });

  it('without a cable there is no button', async () => {
    show(CablePage);
    await screen.findByText('No cable plugged in');
    expect(screen.queryByRole('button', { name: /connect/i })).toBeNull();
  });

  it('on a PC that others use it warns with the address the PC itself has, names the other PCs from the list, and asks with the PIN', async () => {
    const view = show(CablePage, girni(), { pc: 'girni' });
    expect(await screen.findByText(/mercy, its bot and colleagues reach girni at 10\.9\.8\.7\./)).toBeTruthy();
    await press('Disconnect eth0');
    await hold(true);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.device.set', args: { iface: 'eth0', up: false }, signed: true }));
  });
});

describe('the page Addresses and DNS', () => {
  it('sets an own address and names it in the question, and back to automatic', async () => {
    const view = show(AddressesPage);
    await press('Change the address of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Manual' }));
    const sheet = within(screen.getByRole('dialog', { name: 'Address of Home' }));       // the hosts file has an "Address" too
    fireEvent.change(sheet.getByLabelText('Address'), { target: { value: '192.168.1.20' } });
    type(/Prefix/, '24');
    type('Gateway', '192.168.1.1');
    type('DNS servers', '8.8.8.8, 1.1.1.1');
    await press('Change');
    expect(await screen.findByText(/Change the address of Home\? New: 192\.168\.1\.20\/24\. It goes back in 60 s/)).toBeTruthy();
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({
      id: 'net.ip.set', args: { uuid: 'u-home', method: 'manual', address: '192.168.1.20', prefix: 24, gateway: '192.168.1.1', dns: ['8.8.8.8', '1.1.1.1'] },
    }));
    await press('Change the address of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Automatic' }));
    await press('Change');
    expect(await screen.findByText(/It gets its address by itself\./)).toBeTruthy();
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.ip.set', args: { uuid: 'u-home', method: 'auto' } }));
  });

  it('changes DNS, IPv6 and the hardware address', async () => {
    const view = show(AddressesPage);
    await press('Change the DNS servers of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Own servers' }));
    type('Up to three servers', '9.9.9.9');
    await press('Change');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.dns.set', args: { uuid: 'u-home', auto: false, dns: ['9.9.9.9'] } }));
    await flip('IPv6 of Home');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.ipv6.set', args: { uuid: 'u-home', method: 'disabled' } }));
    await press('Change the hardware address of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Random' }));
    await press('Change');
    await hold(true);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.mac.set', args: { uuid: 'u-home', mac: 'random' }, signed: true }));
  });

  it('adds and removes a name in the hosts file, never one of the system', async () => {
    const view = show(AddressesPage);
    expect(screen.queryByRole('button', { name: 'Remove localhost' })).toBeNull();
    await press('Remove nas');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.hosts.set', args: { remove: ['192.168.1.9 nas'] } }));
    type('Address', '10.0.0.5');
    type('Name', 'printer');
    await press('Add an entry');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.hosts.set', args: { add: ['10.0.0.5 printer'] } }));
  });
});

describe('the page VPN', () => {
  it('switches a profile and WARP, deletes a profile that is off, and imports a file as a secret', async () => {
    const view = show(VpnPage, mercy(), { caps: { warp: true } });
    await flip('VPN office-vpn');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.vpn.up', args: { uuid: 'u-vpn' } }));
    await flip('Cloudflare WARP');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.warp', args: { on: true } }));
    await press('Delete office-vpn');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.vpn.delete', args: { uuid: 'u-vpn' } }));
    const file = new File(['[Interface]'], 'my office.conf');
    Object.defineProperty(file, 'arrayBuffer', { value: async () => new TextEncoder().encode('[Interface]').buffer });
    fireEvent.change(screen.getByLabelText('VPN file'), { target: { files: [file] } });
    expect((screen.getByLabelText('Name') as HTMLInputElement).value).toBe('my-office');
    await press('Add');
    await hold(true);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.vpn.import', args: { kind: 'wireguard', name: 'my-office' }, secret: { file: 'W0ludGVyZmFjZV0' } }));
  });

  it('switches an active profile off', async () => {
    const list = savedList();
    list.rows = list.rows.map((r) => (r.uuid === 'u-vpn' ? { ...r, active: true } : r));
    const view = renderArea(<VpnPage />, { act: acts, topics: { net: mercy(), net_saved: list } });
    await flip('VPN office-vpn');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.vpn.down', args: { uuid: 'u-vpn' } }));
    expect(screen.queryByRole('button', { name: 'Delete office-vpn' })).toBeNull();
  });
});

describe('the page Hotspot', () => {
  it('needs a cable', async () => {
    show(HotspotPage);
    expect(await screen.findByText(/Wi-Fi is the only link of mercy\. A hotspot needs a cable\./)).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Start/ })).toBeNull();
  });

  it('starts with a name and a password and stops', async () => {
    const view = show(HotspotPage, cabled());
    type('Password (at least 8)', 'abcdefgh');
    await press('Start the hotspot');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.hotspot.start', args: { ssid: 'mercy-hotspot' }, secret: { password: 'abcdefgh' } }));
    view.link.tell('net', { ...cabled(), hotspot: { active: true, ssid: 'mercy-hotspot' } });
    await press('Stop');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.hotspot.stop' }));
  });
});

describe('the page Proxy', () => {
  it('switches the mode at once and saves one value by itself', async () => {
    const view = show(ProxyPage);
    fireEvent.click(await screen.findByRole('tab', { name: 'Manual' }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.proxy.set', args: { mode: 'manual' } }));
    view.link.tell('net', mercy({ proxy: { mode: 'manual', http: '', https: '', socks: '', url: '' } }));
    await screen.findByLabelText('HTTP (name:port)');
    type('HTTP (name:port)', 'proxy.lan:3128');
    await press('Save');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.proxy.set', args: { mode: 'manual', http: 'proxy.lan:3128' } }));
    view.link.tell('net', mercy({ proxy: { mode: 'auto', http: '', https: '', socks: '', url: 'http://wpad/x.pac' } }));
    await screen.findByLabelText('Address of the settings file');
    type('Address of the settings file', 'http://wpad/y.pac');
    await press('Save');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ args: { mode: 'auto', url: 'http://wpad/y.pac' } }));
  });

  it('says so where there are no desktop settings', async () => {
    show(ProxyPage, mercy({ proxy: null }));
    expect(await screen.findByText(/has no desktop settings for a proxy/)).toBeTruthy();
  });
});

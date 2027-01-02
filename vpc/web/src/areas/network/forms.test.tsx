import { fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { askedText, renderArea, sayYes } from '../../core/testing.tsx';
import { AddressesPage } from './AddressesPage.tsx';
import { FirewallPage } from './FirewallPage.tsx';
import { HotspotPage } from './HotspotPage.tsx';
import { device, hold, last, mercy, press, saved, savedList, type } from './testing.ts';
import { VpnPage } from './VpnPage.tsx';

const addresses = (list = savedList()) => renderArea(<AddressesPage />, { topics: { net: mercy(), net_saved: list } });
const disabled = (name: string) => (screen.getByRole('button', { name }) as HTMLButtonElement).disabled;

describe('the forms of Addresses and DNS', () => {
  it('shows one entry for lines that say the same, and sends a new one without the spaces of a phone keyboard', async () => {
    const list = savedList();
    list.hosts = [...list.hosts, { ip: '192.168.1.9', name: 'nas' }, { ip: '127.0.0.1', name: 'localhost' }];
    const view = addresses(list);
    expect(await screen.findAllByRole('button', { name: 'Remove nas' })).toHaveLength(1);
    expect(screen.getAllByText('localhost')).toHaveLength(1);
    type('Address', ' 10.0.0.5 ');
    type('Name', 'printer ');
    await press('Remove nas');
    expect(await askedText()).toMatch(/^Change the hosts file of mercy\? Without nas \(192\.168\.1\.9\)\. It goes back/);
    fireEvent.click(within(document.querySelector('dialog[open]')!).getByRole('button', { name: 'Cancel' }));
    await press('Add an entry');
    expect(await askedText()).toContain('? New: printer (10.0.0.5). It goes back');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.hosts.set', args: { add: ['10.0.0.5 printer'] } }));
  });

  it('does not send an address that is none, and says what is wrong', async () => {
    const view = addresses();
    await press('Change the address of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Manual' }));
    const sheet = within(screen.getByRole('dialog', { name: 'Address' }));
    expect(sheet.getByText('Home')).toBeTruthy();
    const address = (value: string) => fireEvent.change(sheet.getByLabelText('Address'), { target: { value } });
    address('192.168.1.999');
    expect(disabled('Change')).toBe(true);
    expect(sheet.getByText('999 is too large: each number goes up to 255.')).toBeTruthy();
    address('192.168.1');
    expect(sheet.getByText('The address has four numbers, as 192.168.1.20.')).toBeTruthy();
    address(' 192.168.1.20 ');
    type('DNS servers', '1.1.1.1 8.8.8.8 9.9.9.9 8.8.4.4');
    expect(sheet.getByText('At most three DNS servers.')).toBeTruthy();
    type('DNS servers', '1.1.1.1');
    await press('Change');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.ip.set', args: { address: '192.168.1.20', dns: ['1.1.1.1'] } }));
  });

  it('drops no DNS server in silence', async () => {
    addresses();
    await press('Change the DNS servers of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Own servers' }));
    type('Up to three servers', '1.1.1.1 8.8.8.8 9.9.9.9 8.8.4.4');
    expect(disabled('Change')).toBe(true);
    expect(screen.getByText('At most three servers.')).toBeTruthy();
  });

  it('takes no word for a DNS server, and IPv6 as well as IPv4', async () => {
    addresses();
    await press('Change the DNS servers of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Own servers' }));
    type('Up to three servers', '1.1.1.1 notes');
    expect(disabled('Change')).toBe(true);
    expect(screen.getByText('"notes" is not the address of a server.')).toBeTruthy();
    type('Up to three servers', '1.1.1.1 2606:4700:4700::1111');
    expect(disabled('Change')).toBe(false);
  });

  it('says below the field that a text was too long for it, until it fits', async () => {
    addresses();
    await press('Change the DNS servers of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Own servers' }));
    const field = screen.getByLabelText<HTMLInputElement>('Up to three servers');
    type('Up to three servers', '1'.repeat(300));
    expect(field.value).toHaveLength(253);
    expect(document.getElementById(field.getAttribute('aria-describedby')!)!.textContent).toBe('Too long: 253 characters fit here, the rest is left out.');
    type('Up to three servers', '1.1.1.1');
    expect(screen.queryByText(/Too long/)).toBeNull();
  });

  it('names what another connection is set to in words', async () => {
    const list = savedList();
    list.rows = [...list.rows, saved({ uuid: 'u-share', name: 'Share', type: 'ethernet', active: false, device: null, mac: 'random', ipv4: { method: 'shared', dns: [], auto_dns: true } })];
    addresses(list);
    await press(/^Share.*Shared with others/);
    expect(screen.getByRole('button', { name: /^Share/ }).getAttribute('aria-current')).toBe('true');
    expect(screen.getByText('Random')).toBeTruthy();
  });
});

describe('a VPN from a file', () => {
  const choose = (text: string | Uint8Array, name: string, wait = 0) => {
    const file = new File([text as BlobPart], name);
    const read = () => new Promise((done) => { setTimeout(() => done(new TextEncoder().encode(String(text)).buffer), wait); });
    Object.defineProperty(file, 'arrayBuffer', { value: read });
    fireEvent.change(screen.getByLabelText('VPN file'), { target: { files: [file] } });
  };
  const show = () => renderArea(<VpnPage />, { topics: { net: mercy(), net_saved: savedList() } });

  it('knows an OpenVPN file by what is in it, and suggests a name that the PC takes', async () => {
    const view = show();
    await screen.findByLabelText('VPN file');
    choose('client\nremote vpn.example.org 1194\n', '.office (1).conf');
    expect(await screen.findByText(/^OpenVPN file of/)).toBeTruthy();
    expect((screen.getByLabelText('Name') as HTMLInputElement).value).toBe('office-1');
    await press('Add');
    await hold(true);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.vpn.import', args: { kind: 'openvpn', name: 'office-1' } }));
  });

  it('sends the right kind also when Add comes before the file has been read', async () => {
    const view = show();
    await screen.findByLabelText('VPN file');
    choose('client\nremote vpn.example.org 1194\n', 'office.conf', 100);
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await hold(true);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.vpn.import', args: { kind: 'openvpn', name: 'office' } }));
  });

  it('says why a file or a name cannot be taken', async () => {
    show();
    await screen.findByLabelText('VPN file');
    choose('x'.repeat(300 * 1024), 'big.conf');
    expect(await screen.findByText('The file is larger than 256 KB, so it is no VPN file.')).toBeTruthy();
    expect(disabled('Add')).toBe(true);
    type('Name', 'my office');
    expect(screen.getByText(/beginning with a letter or a digit/)).toBeTruthy();
  });
});

describe('what cannot be done now', () => {
  it('a hotspot waits for Wi-Fi to be on', async () => {
    const net = mercy({ devices: [device(), device({ iface: 'enp12s0', type: 'ethernet' })] });
    renderArea(<HotspotPage />, { topics: { net: { ...net, wifi: { ...net.wifi!, enabled: false } } } });
    expect(await screen.findByText('Wi-Fi is off on mercy. Turn it on first.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Start the/ })).toBeNull();
  });

  it('a narrow rule of the firewall is named in its own words', async () => {
    const rule = { op: 'deny', port: 'proto tcp from any to 10.0.0.1 port 22', proto: 'tcp', from: '' };
    renderArea(<FirewallPage />, { act: () => ({ active: true, default_in: 'deny', ssh_allowed: true, rules: [rule], would_close: [] }) });
    expect(await screen.findByText('Deny proto tcp from any to 10.0.0.1 port 22')).toBeTruthy();
  });
});

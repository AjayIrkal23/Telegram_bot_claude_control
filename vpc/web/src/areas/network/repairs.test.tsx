import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { useSession, VpcError } from '../../core/index.ts';
import { askedText, renderArea, sayYes } from '../../core/testing.tsx';
import { AddressesPage } from './AddressesPage.tsx';
import { CablePage } from './CablePage.tsx';
import { FirewallPage } from './FirewallPage.tsx';
import { PortsPage } from './PortsPage.tsx';
import { SpeedPage } from './SpeedPage.tsx';
import { device, flip, hold, last, mercy, networks, press, saved, savedList, type } from './testing.ts';
import { UsagePage } from './UsagePage.tsx';
import { VpnPage } from './VpnPage.tsx';
import { WifiPage } from './WifiPage.tsx';

beforeAll(() => { Element.prototype.scrollIntoView ??= () => {}; });

const later = () => { let end!: (value: unknown) => void; const wait = new Promise((done) => { end = done; }); return { wait, end }; };
const enter = (name: string) => fireEvent.submit(screen.getByRole('button', { name }).closest('form')!);
const settle = () => act(() => new Promise((done) => { setTimeout(done, 30); }));

describe('a form', () => {
  it('sends once however often he presses, and says that it works', async () => {
    const { wait, end } = later();
    const view = renderArea(<PortsPage />, { act: (id) => (id === 'net.ping' ? wait : { rows: [] }) });
    await screen.findByLabelText('Name or address');
    type('Name or address', 'nas');
    enter('Ping');
    enter('Ping');
    await settle();
    enter('Ping');
    await settle();
    expect(view.link.ran.filter((r) => r.id === 'net.ping')).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Ping' }).getAttribute('aria-busy')).toBe('true');
    await act(async () => { end({ host: 'nas', sent: 5, received: 0, loss_pct: 100, avg_ms: null, min_ms: null, max_ms: null }); });
    type('Name or address', 'printer');
    expect(await screen.findByText('nas: 0 of 5 answered.')).toBeTruthy();                   // whose answer it is, also when the field says another name
    expect(screen.getByRole('button', { name: 'Ping' }).getAttribute('aria-busy')).toBeNull();
  });
});

describe('a browser that is locked', () => {
  const locked = { state: 'locked' as const, unlocked: false };
  const shut = () => new VpcError('locked', 'mercy is locked.');
  /** The page comes up while the browser is locked already, as after a reload. */
  const Later = ({ Page }: { Page: () => React.ReactNode }) => (useSession().state === 'locked' ? <Page /> : null);

  it('says so on the pages that ask vpc-root, in place of a wait that never ends, and asks once it is open', async () => {
    for (const [Page, asks] of [[FirewallPage, 'net.firewall.status'], [PortsPage, 'net.ports']] as const) {
      const view = renderArea(<Later Page={Page} />, { unlocked: false, act: () => ({ rows: [], rules: [], would_close: [] }) });
      act(() => view.link.set(locked));
      await settle();
      expect(screen.getByText('mercy is locked.'), asks).toBeTruthy();
      expect(view.link.ran, asks).toEqual([]);
      view.unmount();
    }
  });

  it('shows no more what it had seen, and reads it again after the unlock', async () => {
    const view = renderArea(<PortsPage />, { act: () => ({ rows: [{ proto: 'tcp', addr: '0.0.0.0', port: 3000, process: 'node', pid: 7, user: 'docketrun' }] }) });
    await screen.findByText('node');
    act(() => view.link.set(locked));
    expect(screen.queryByText('node')).toBeNull();
    expect(screen.getByText('mercy is locked.')).toBeTruthy();
    act(() => view.link.set({ state: 'ready', unlocked: true }));
    expect(await screen.findByText('node')).toBeTruthy();
  });

  it('says it once on the page of the usage', async () => {
    renderArea(<UsagePage />, { topics: { net: shut(), netuse: shut() } });
    await screen.findByText('mercy is locked.');
    expect(screen.getAllByText('mercy is locked.')).toHaveLength(1);
  });

  it('forgets a password that was shown', async () => {
    const view = renderArea(<WifiPage />, {
      act: (id) => (id === 'net.wifi.share' ? { password: 'hunter2-secret', qr: 'WIFI:T:WPA;S:Home;P:hunter2-secret;;' } : true),
      topics: { net: mercy(), wifi: networks, net_saved: savedList() },
    });
    await press(/^Home.*In use/);
    await press('Show password');
    await hold(true);
    await screen.findByText('hunter2-secret');
    act(() => view.link.set({ unlocked: false }));
    expect(screen.queryByText('hunter2-secret')).toBeNull();
    act(() => view.link.set({ unlocked: true }));
    expect(screen.queryByText('hunter2-secret')).toBeNull();
  });
});

describe('Wi-Fi', () => {
  it('calls a network open that encrypts by itself, whose name for that is OWE-TM, and asks no password for it', async () => {
    const rows = [{ ssid: 'Airport', ssid_b64: 'QWlycG9ydA', signal: 80, security: 'OWE-TM', freq: 5180, saved_uuid: null, active: false }];
    const view = renderArea(<WifiPage />, { topics: { net: mercy(), wifi: { rows }, net_saved: savedList() } });
    expect(screen.getByText('5 GHz · Open')).toBeTruthy();
    await press(/^Airport/);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.join', args: { ssid: 'QWlycG9ydA', hidden: false } }));
    expect(view.link.ran.at(-1)!.secret).toBeUndefined();
  });

  it('a switch works until the PC shows the new value, and does not jump back meanwhile', async () => {
    const view = renderArea(<WifiPage />, { topics: { net: mercy(), wifi: networks, net_saved: savedList() } });
    await press(/^Home.*In use/);
    const knob = () => screen.getByRole('switch', { name: 'Join by itself' });
    await act(async () => { fireEvent.click(knob()); });
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.autoconnect', args: { on: false } }));
    await settle();
    expect(knob().getAttribute('aria-busy')).toBe('true');
    const list = savedList();
    list.rows = list.rows.map((r) => (r.uuid === 'u-home' ? { ...r, autoconnect: false } : r));
    await act(async () => { view.link.tell('net_saved', list); });
    await waitFor(() => expect(knob().getAttribute('aria-busy')).toBeNull());
    expect(knob().getAttribute('aria-checked')).toBe('false');
  });
});

describe('the firewall', () => {
  const state = (over: object = {}) => ({ active: false, default_in: 'deny', ssh_allowed: true, rules: [], would_close: [], ...over });
  const show = (over: object = {}) => renderArea(<FirewallPage />, { act: (id) => (id === 'net.firewall.status' ? state(over) : true) });

  it('asks short and shows below, as a row, the rule and for whom the port is opened', async () => {
    show();
    await screen.findByLabelText('Port');
    const rows = () => [...document.querySelectorAll('dialog[open]:not([data-closing]) li')].map((one) => one.textContent);
    type('Port', '8080');
    type(/Only from/, '192.168.1.0/24');
    await press('Allow');
    expect(await askedText()).toMatch(/^Add this rule on mercy\? /);
    expect(rows()).toEqual(['Allow 8080/tcpfrom 192.168.1.0/24']);
    expect(document.querySelector('dialog[open] [data-answer]')!.textContent).toBe('Add this rule on mercy');
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await settle();
    type(/Only from/, '');
    await press('Allow');
    await askedText();
    expect(rows()).toEqual(['Allow 8080/tcpfrom anywhere']);
  });

  it('says which rule keeps SSH out, where one is there but shut out', async () => {
    show({ ssh_allowed: false, rules: [{ op: 'deny', port: 22, proto: 'tcp', from: '' }, { op: 'allow', port: 22, proto: 'tcp', from: '' }] });
    expect(await screen.findByText('One of the rules keeps SSH (port 22) out. Take that one away on the PC first.')).toBeTruthy();
    expect(screen.queryByText(/First allow port 22/)).toBeNull();
  });

  it('does not say that something is kept out while it is off', async () => {
    show();
    expect(await screen.findByText('Off: everything is let in')).toBeTruthy();
  });

  it('takes a port as he reads it, not as a computer does', async () => {
    show();
    await screen.findByLabelText('Port');
    for (const text of ['0x50', '1e3', '0', '65536', '-1']) {
      type('Port', text);
      expect((screen.getByRole('button', { name: 'Allow' }) as HTMLButtonElement).disabled, text).toBe(true);
    }
    type('Port', '443');
    expect((screen.getByRole('button', { name: 'Allow' }) as HTMLButtonElement).disabled).toBe(false);
  });
});

describe('addresses and names', () => {
  it('leaves out only what the system needs, and says how many names are not shown', async () => {
    const list = { ...savedList(), hosts: [{ ip: '127.0.0.1', name: 'localhost' }, { ip: '127.0.1.1', name: 'mercy' }, { ip: '::1', name: 'ip6-loopback' }, { ip: '127.0.0.1', name: 'shop.test' }], hosts_more: 1200 };
    const view = renderArea(<AddressesPage />, { topics: { net: mercy(), net_saved: list } });
    await press('Remove shop.test');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.hosts.set', args: { remove: ['127.0.0.1 shop.test'] } }));
    for (const name of ['localhost', 'mercy', 'ip6-loopback']) expect(screen.queryByRole('button', { name: `Remove ${name}` })).toBeNull();
    expect(screen.getByText('1200 more entries are not shown.')).toBeTruthy();
  });

  it('asks in words and not in those of the settings: the built-in hardware address', async () => {
    renderArea(<AddressesPage />, { topics: { net: mercy(), net_saved: savedList() } });
    await press('Change the hardware address of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Built in' }));
    await press('Change');
    expect(await askedText()).toContain('Change the hardware address of Home on mercy to the built-in one?');
  });

  it('asks in words and not in those of the settings: IPv6 off, on a PC that others use', async () => {
    renderArea(<AddressesPage />, { pc: 'girni', topics: { net: mercy(), net_saved: savedList() } });
    await flip('IPv6 of Home');
    expect(await askedText()).toContain('Set IPv6 of Home to off on girni?');
  });

  it('suggests no IPv6 gateway for an IPv4 address', async () => {
    const list = savedList();
    list.rows = [saved({ uuid: 'u-home' })];
    renderArea(<AddressesPage />, { topics: { net: mercy({ devices: [device({ gateway: 'fe80::1' })] }), net_saved: list } });
    await press('Change the address of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Manual' }));
    expect((within(screen.getByRole('dialog', { name: 'Address' })).getByLabelText('Gateway') as HTMLInputElement).value).toBe('');
  });
});

describe('words for what a port is doing', () => {
  it('has no raw word of NetworkManager', async () => {
    const cable = (iface: string, state: string) => device({ iface, type: 'ethernet', state, uuid: null, uplink: false, ip4: null, speed_mbps: null });
    const devices = [device(), cable('a0', 'connecting (getting IP configuration)'), cable('a1', 'connected (externally)'), cable('a2', 'deactivating'), cable('a3', 'connection failed')];
    renderArea(<CablePage />, { topics: { net: mercy({ devices }) } });
    for (const words of ['Connecting', 'Connected by another program', 'Disconnecting', 'The connection failed']) expect(await screen.findByText(words)).toBeTruthy();
  });
});

describe('what goes wrong is said', () => {
  it('a VPN file that this device cannot read', async () => {
    const view = renderArea(<VpnPage />, { topics: { net: mercy(), net_saved: savedList() } });
    await screen.findByLabelText('VPN file');
    const file = new File(['[Interface]'], 'office.conf');
    Object.defineProperty(file, 'arrayBuffer', { value: () => Promise.reject(new DOMException('gone', 'NotReadableError')) });
    fireEvent.change(screen.getByLabelText('VPN file'), { target: { files: [file] } });
    expect(await screen.findByText('This device cannot read that file. Choose it again.')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Add' }) as HTMLButtonElement).disabled).toBe(true);
    expect(last(view)).toBeUndefined();
  });

  it('an error of the speed test beside the figures that are still there', async () => {
    const view = renderArea(<SpeedPage />, { act: (id) => (id === 'speed.history' ? { rows: [] } : true), topics: { speed: { phase: 'idle', mbps: 0, bytes: 0 } } });
    await screen.findByRole('button', { name: 'Run' });
    act(() => view.link.tell('speed', new VpcError('failed', 'The test cannot be watched.')));
    expect(await screen.findByText('The test cannot be watched.')).toBeTruthy();
  });
});

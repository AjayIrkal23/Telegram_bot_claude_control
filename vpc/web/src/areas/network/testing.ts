/** What the two PCs send, for the tests of the network pages. Names of networks are made up and hostile on purpose. */
import { act, fireEvent, screen } from '@testing-library/react';
import { holdToConfirm, typePin, type renderArea } from '../../core/testing.tsx';
import type { Device, Net, Saved, SavedList } from './types.ts';

export const device = (over: Partial<Device> = {}): Device => ({
  iface: 'wlp13s0', type: 'wifi', state: 'connected', connection: 'Home', uuid: 'u-home', mac: 'AA:BB:CC:00:00:01', speed_mbps: null, rx_bps: 2048, tx_bps: 1024,
  ip4: '192.168.29.12/24', ip6: null, gateway: '192.168.29.1', dns: ['192.168.29.1'], uplink: true, readonly: false, ...over,
});

export const mercy = (over: Partial<Net> = {}): Net => ({
  devices: [device(), device({ iface: 'enp12s0', type: 'ethernet', state: 'unavailable', connection: null, uuid: null, uplink: false, ip4: null, gateway: null, dns: [] })],
  wifi: { enabled: true, iface: 'wlp13s0', ssid: 'Home', signal: 75, bitrate: 39, freq: 2417 }, connectivity: 'full', warp: 'disconnected',
  proxy: { mode: 'none', http: '', https: '', socks: '', url: '' }, hotspot: { active: false, ssid: null }, ...over,
});

export const girni = (): Net => mercy({
  devices: [device({ iface: 'eth0', type: 'ethernet', connection: 'Wired', uuid: 'u-wired', ip4: '10.9.8.7/24', speed_mbps: 1000 })],
  wifi: null, warp: null,
});

export const saved = (over: Partial<Saved> = {}): Saved => ({
  uuid: 'u-home', name: 'Home', type: 'wifi', autoconnect: true, priority: 0, active: true, device: 'wlp13s0', metered: 'unknown',
  ipv4: { method: 'auto', dns: [], auto_dns: true }, ipv6: { method: 'auto' }, mac: '', ...over,
});

export const savedList = (): SavedList => ({
  rows: [saved(), saved({ uuid: 'u-cafe', name: '<img src=x onerror=alert(1)>', active: false, device: null }), saved({ uuid: 'u-wired', name: 'Office', type: 'ethernet' }),
    saved({ uuid: 'u-vpn', name: 'office-vpn', type: 'wireguard', active: false, device: null })],
  hosts: [{ ip: '127.0.0.1', name: 'localhost' }, { ip: '192.168.1.9', name: 'nas' }],
});

export const networks = {
  rows: [
    { ssid: 'Home', ssid_b64: 'SG9tZQ', signal: 75, security: 'WPA2', freq: 2417, saved_uuid: 'u-home', active: true },
    { ssid: '<img src=x onerror=alert(1)>', ssid_b64: 'aW1n', signal: 60, security: 'WPA2', freq: 5180, saved_uuid: 'u-cafe', active: false },
    { ssid: 'Guest', ssid_b64: 'R3Vlc3Q', signal: 40, security: 'WPA2 WPA3', freq: 5180, saved_uuid: null, active: false },
    { ssid: 'Open Net', ssid_b64: 'T3Blbg', signal: 30, security: '', freq: 2412, saved_uuid: null, active: false },
  ],
};

/** Waits for the control outside `act`: inside it React holds back the very update that is waited for. */
const click = async (element: HTMLElement) => act(async () => { fireEvent.click(element); });
export const press = async (name: string | RegExp) => click(await screen.findByRole('button', { name }));
export const flip = async (name: string) => click(await screen.findByRole('switch', { name }));
export const hold = async (pin = false) => { await holdToConfirm(); if (pin) await typePin(); };
export const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
type Ran = ReturnType<typeof renderArea>;
export const last = (view: Ran) => view.link.ran.filter((r) => !['net.public_ip', 'net.firewall.status', 'net.ports', 'speed.history', 'net.history'].includes(r.id)).at(-1);

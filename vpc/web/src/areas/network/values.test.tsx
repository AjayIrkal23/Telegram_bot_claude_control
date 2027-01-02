import { act, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderApp } from '../../core/testing.tsx';
import areas from './index.tsx';
import { device, mercy, saved, savedList } from './testing.ts';
import type { Net, Saved } from './types.ts';
import { kindWord, portState } from './words.ts';

const caps = { wifi: true, warp: true };
const show = (net: Net, rows: Saved[] = savedList().rows, speed: object = { phase: 'idle', mbps: 0, bytes: 0 }) =>
  renderApp(['mercy', 'settings'], { areas, caps, topics: { net, net_saved: { ...savedList(), rows }, speed } });
/** The words at the end of a row of the settings: what stands there beside its title. */
const end = (title: string) => screen.getByRole('button', { name: new RegExp(`^${title}`) }).textContent!.slice(title.length);
const cable = (over = {}) => device({ iface: 'enp12s0', type: 'ethernet', connection: 'Office', uuid: 'u-wired', uplink: true, ...over });

describe('the rows of the settings', () => {
  it('say how things are, in the words of the approved picture', async () => {
    show(mercy(), savedList().rows, { phase: 'done', mbps: 0, bytes: 0, result: { down_mbps: 72.4, up_mbps: 50 } });
    await waitFor(() => expect(end('Wi-Fi')).toBe('Home'));
    expect(['Cable ports', 'Addresses and DNS', 'VPN', 'Hotspot', 'Proxy', 'Speed test'].map(end))
      .toEqual(['None connected', 'Automatic', 'Off', 'Needs a cable', 'None', '72 down, 50 up']);
    expect(['Firewall', 'Ports', 'Usage'].map(end)).toEqual(['', '', '']);                 // what they would say needs the unlock
  });

  it('follow what changes', async () => {
    const vpn = (name: string) => saved({ uuid: name, name, type: 'wireguard', active: true });
    const net = mercy({
      devices: [device({ uplink: false }), cable(), cable({ iface: 'eth1', uuid: null, uplink: false })], warp: 'connected', hotspot: { active: true, ssid: 'x' },
      proxy: { mode: 'auto', http: '', https: '', socks: '', url: '' },
    });
    const wired = saved({ uuid: 'u-wired', name: 'Office', type: 'ethernet', ipv4: { method: 'manual', address: '10.0.0.2', prefix: 24, dns: [], auto_dns: false } });
    const view = show(net, [saved(), wired], { phase: 'down', mbps: 90, bytes: 1 });
    await waitFor(() => expect(end('VPN')).toBe('WARP'));
    expect(['Cable ports', 'Addresses and DNS', 'Hotspot', 'Proxy', 'Speed test'].map(end)).toEqual(['2 connected', 'Manual', 'On', 'Automatic', 'Running']);
    act(() => view.link.tell('net_saved', { rows: [vpn('office')], hosts: [] }));
    expect(end('VPN')).toBe('2 on');
    act(() => view.link.tell('net', mercy({ devices: [cable()], wifi: { ...net.wifi!, enabled: false } })));
    expect(['Wi-Fi', 'Cable ports', 'VPN', 'Hotspot'].map(end)).toEqual(['Off', 'Connected', 'office', 'Off']);
    act(() => view.link.tell('net_saved', { rows: [], hosts: [] }));
    expect(end('VPN')).toBe('None');
  });

  it('say nothing while nothing is known, or while the PC has nothing of the kind', async () => {
    show(mercy({ devices: [device()], proxy: null, connectivity: 'none', wifi: { ...mercy().wifi!, ssid: null } }), []);
    await waitFor(() => expect(end('Wi-Fi')).toBe('Not connected'));
    expect(['Cable ports', 'Addresses and DNS', 'Proxy', 'Speed test'].map(end)).toEqual(['', '', '', '']);
  });
});

describe('words for ports', () => {
  it('knows the kinds that lead out through others, and the steps on the way to a connection', () => {
    expect(['bridge', 'bond', 'vlan', 'wifi', 'ib'].map(kindWord)).toEqual(['Bridge', 'Joined ports', 'VLAN', 'Wi-Fi', 'ib']);
    expect(['connected', 'connected (local only)', 'connecting (prepare)', 'unavailable', 'something new'].map(portState))
      .toEqual(['Connected', 'Connected', 'Connecting', 'No cable plugged in', 'something new']);
  });
});

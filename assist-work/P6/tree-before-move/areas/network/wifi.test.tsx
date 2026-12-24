import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { device, flip, girni, hold, last, mercy, networks, press, savedList, type } from './testing.ts';
import { WifiPage } from './WifiPage.tsx';

const acts = (id: string) => (id === 'net.wifi.share' ? { password: 'hunter2-secret', qr: 'WIFI:T:WPA;S:Home;P:hunter2-secret;;' } : true);
const show = (net = mercy(), options: Parameters<typeof renderArea>[1] = {}) =>
  renderArea(<WifiPage />, { act: acts, topics: { net, wifi: networks, net_saved: savedList() }, ...options });
const two = () => mercy({ devices: [device(), device({ iface: 'enp12s0', type: 'ethernet', uplink: true, connection: 'Office' })] });

describe('the page Wi-Fi', () => {
  it('keeps the switch off limits while Wi-Fi is the only link and says why, but offers off for a while and flight mode', async () => {
    const view = show();
    expect((await screen.findByRole('switch', { name: 'Wi-Fi' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/only link: use "Off for a while"/)).toBeTruthy();
    await press('Off for a while: 5 min');
    await hold();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.off_for', args: { minutes: 5 }, signed: true }));
    await press('Flight mode for a while: 1 min');
    await hold();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.airplane_for', args: { minutes: 1 } }));
  });

  it('turns Wi-Fi off with a question when a cable carries the link too', async () => {
    const view = show(two());
    await flip('Wi-Fi');
    expect(await screen.findByText(/Turn Wi-Fi off on mercy\?/)).toBeTruthy();
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.radio', args: { on: false }, signed: true }));
  });

  it('shows the names that strangers choose as text only', async () => {
    const view = show();
    expect(await screen.findAllByText('<img src=x onerror=alert(1)>')).toBeTruthy();
    expect(view.container.querySelector('img[src="x"]')).toBeNull();
  });

  it('joins a saved network by its connection and a new one by its name as bytes, with the password sealed', async () => {
    const view = show();
    await press(/^<img.*5 GHz/);                    // the row in reach, not the one among the saved networks
    expect(await screen.findByText(/Switch mercy to <img src=x onerror=alert\(1\)>\?/)).toBeTruthy();
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.connect', args: { uuid: 'u-cafe' } }));
    await press(/^Guest/);
    type('Password', 'correct horse');
    await press('Join');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.join', args: { ssid: 'R3Vlc3Q', hidden: false }, secret: { password: 'correct horse' } }));
    await press(/^Open Net/);
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.join', args: { ssid: 'T3Blbg', hidden: false } }));
    expect(view.link.ran.at(-1)!.secret).toBeUndefined();
  });

  it('a hidden network goes with its name and is marked hidden', async () => {
    const view = show();
    await press('Join a hidden network');
    type('Name of the network', 'Café');
    type('Password', 'abcdefgh');
    await press('Join');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.join', args: { ssid: 'Q2Fmw6k', hidden: true } }));
  });

  it('looks for networks when asked', async () => {
    const view = show();
    await press('Scan');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.scan' }));
  });

  it('shows a password only after he asked for it with a held button and the PIN', async () => {
    const view = show();
    await press(/^Home.*Joined by itself|^Home.*In use/);
    expect(screen.queryByText('hunter2-secret')).toBeNull();
    await press('Show password');
    await hold(true);
    expect(await screen.findByText('hunter2-secret')).toBeTruthy();
    expect(screen.getByRole('img', { name: 'QR code that joins Home' })).toBeTruthy();
    expect(last(view)).toMatchObject({ id: 'net.wifi.share', args: { uuid: 'u-home' }, signed: true });
  });

  it('changes what a saved network does by itself and forgets it', async () => {
    const view = show();
    await press(/^<img.*Joined by itself/);
    await flip('Join by itself');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.autoconnect', args: { uuid: 'u-cafe', on: false, priority: 0 } }));
    fireEvent.click(screen.getByRole('button', { name: /^Data is limited/ }));
    fireEvent.click(await screen.findByRole('radio', { name: 'Yes' }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.metered', args: { uuid: 'u-cafe', value: 'yes' } }));
    await press('Forget');
    await press('Yes');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.forget', args: { uuid: 'u-cafe' } }));
  });

  it('on a PC without a card says so and offers nothing', async () => {
    show(girni(), { pc: 'girni' });
    expect(await screen.findByText('girni has no Wi-Fi card.')).toBeTruthy();
    expect(screen.queryByRole('switch')).toBeNull();
  });

  it('draws no control for an action that the system of the PC does not have', async () => {
    const view = show(two());
    await screen.findByRole('switch', { name: 'Wi-Fi' });
    const actions = new Map([...view.link.get().actions].filter(([id]) => !['net.wifi.scan', 'net.wifi.radio', 'net.airplane_for'].includes(id)));
    act(() => view.link.set({ actions }));
    expect(screen.queryByRole('switch', { name: 'Wi-Fi' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Scan' })).toBeNull();
    expect(screen.queryByText('Flight mode for a while')).toBeNull();
    expect(screen.getByText('Off for a while')).toBeTruthy();
  });
});

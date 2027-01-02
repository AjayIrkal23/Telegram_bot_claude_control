import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { askedText, renderArea, sayYes } from '../../core/testing.tsx';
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
    await press('Flight mode: 1 min');
    await hold();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.airplane_for', args: { minutes: 1 } }));
  });

  it('turns Wi-Fi off with a question when a cable carries the link too', async () => {
    const view = show(two());
    await flip('Wi-Fi');
    expect(await screen.findByText(/Turn off Wi-\u2060?Fi on mercy\?/)).toBeTruthy();
    await sayYes();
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
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.connect', args: { uuid: 'u-cafe' } }));
    await press(/^Guest/);
    type('Password', 'correct horse');
    await press('Join');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.join', args: { ssid: 'R3Vlc3Q', hidden: false }, secret: { password: 'correct horse' } }));
    await press(/^Open Net/);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.join', args: { ssid: 'T3Blbg', hidden: false } }));
    expect(view.link.ran.at(-1)!.secret).toBeUndefined();
  });

  it('a hidden network goes with its name and is marked hidden', async () => {
    const view = show();
    await press('Join a hidden network');
    type('Name of the network', 'Café');
    type('Password', 'abcdefgh');
    await press('Join');
    await sayYes();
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
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.autoconnect', args: { uuid: 'u-cafe', on: false, priority: 0 } }));
    fireEvent.click(screen.getByRole('button', { name: /^Data is limited/ }));
    fireEvent.click(await screen.findByRole('radio', { name: 'Yes' }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.metered', args: { uuid: 'u-cafe', value: 'yes' } }));
    await press('Forget');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.forget', args: { uuid: 'u-cafe' } }));
  });

  it.each([['the only link', mercy(), /mercy uses this network now and has no other link: it does not answer until the network comes back by itself after 60 s\.$/],
    ['beside a cable', two(), /mercy uses this network now\. It comes back after 60 s unless you keep it\.$/]] as const)(
    'says what follows before the network in use is forgotten: %s', async (_, net, says) => {
      const view = show(net);
      await press(/^Home.*In use/);
      await press('Forget');
      expect(await askedText()).toMatch(says);
      await sayYes();
      await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'net.wifi.forget', args: { uuid: 'u-home' } }));
    });

  it('says nothing of the kind about a network that is not in use', async () => {
    show();
    await press(/^<img.*Joined by itself/);
    await press('Forget');
    expect(await askedText()).toMatch(/^Forget <img .* on mercy\? ?$/);
  });

  it('names "Off for a while" only where that row stands', async () => {
    show(mercy(), { caps: { nm: false } });
    await screen.findByText('In reach');
    expect(screen.queryByText(/Off for a while/)).toBeNull();
  });

  it.each([[true, 'on the live screen'], [false, 'at mercy itself']])('says where a network with a user is joined, with a desktop: %s', async (desktop, where) => {
    const rows = [{ ...networks.rows[2], ssid: 'Campus', security: 'WPA2 802.1X' }];
    show(mercy(), { caps: { desktop }, topics: { net: mercy(), wifi: { rows }, net_saved: savedList() } });
    expect(await screen.findByText(`Needs a user and a certificate: join it ${where}.`)).toBeTruthy();
  });

  const joins = (view: ReturnType<typeof show>) => view.link.ran.filter(({ id }) => id === 'net.autoconnect').map(({ args }) => [args.on, args.priority]);
  const rankHighest = async () => {
    fireEvent.click(screen.getByRole('button', { name: /^Priority/ }));
    fireEvent.click(await screen.findByRole('radio', { name: 'Highest' }));
  };
  const switchOff = async () => { await flip('Join by itself'); await sayYes(); };
  const home = (autoconnect: boolean, priority: number) => { const list = savedList(); list.rows[0] = { ...list.rows[0], autoconnect, priority }; return list; };

  it('does not switch joining on again with a priority chosen before the list shows the switch', async () => {
    const view = show();
    await press(/^Home.*In use/);
    await switchOff();
    await rankHighest();
    await sayYes();             // what is sent says "off" still, so it is asked as the switch was
    await vi.waitFor(() => expect(joins(view)).toEqual([[false, 0], [false, 100]]));
  });

  it('builds on the list again once it has shown what was sent', async () => {
    const view = show();
    await press(/^Home.*In use/);
    await switchOff();
    await act(async () => view.link.tell('net_saved', home(false, 0)));
    await act(async () => view.link.tell('net_saved', home(false, 10)));       // then changed at the PC
    await flip('Join by itself');
    await vi.waitFor(() => expect(joins(view)).toEqual([[false, 0], [true, 10]]));
  });

  it('keeps a priority just chosen when the switch follows before the list shows it', async () => {
    const view = show();
    await press(/^Home.*In use/);
    await rankHighest();
    await vi.waitFor(() => expect(joins(view)).toEqual([[true, 100]]));
    await switchOff();
    await vi.waitFor(() => expect(joins(view)).toEqual([[true, 100], [false, 100]]));
  });

  const reopen = async () => {
    fireEvent.click(screen.getByRole('button', { name: /close/i }));
    await press(/^Home.*In use/);
  };

  it('keeps what it just sent when the sheet is closed and opened again before the list shows it', async () => {
    const view = show();
    await press(/^Home.*In use/);
    await switchOff();
    await reopen();
    await rankHighest();
    await sayYes();
    await vi.waitFor(() => expect(joins(view)).toEqual([[false, 0], [false, 100]]));
  });

  it('builds on the list again once it has shown what was sent, also when the sheet was closed by then', async () => {
    const view = show();
    await press(/^Home.*In use/);
    await switchOff();
    fireEvent.click(screen.getByRole('button', { name: /close/i }));
    await act(async () => view.link.tell('net_saved', home(false, 0)));
    await act(async () => view.link.tell('net_saved', home(false, 10)));       // then changed at the PC
    await press(/^Home.*In use/);
    await flip('Join by itself');
    await vi.waitFor(() => expect(joins(view)).toEqual([[false, 0], [true, 10]]));
  });

  it('leaves nothing behind when two quick changes are both refused', async () => {
    const fail: (() => void)[] = [];
    let slow = true;
    const view = show(mercy(), { act: () => (slow ? new Promise((_, no) => fail.push(() => no(new Error('NetworkManager said no.')))) : true) });
    await press(/^Home.*In use/);
    await switchOff();
    await rankHighest();
    await sayYes();
    await act(async () => fail.forEach((no) => no()));
    slow = false;
    fireEvent.click(screen.getByRole('button', { name: /^Priority/ }));
    fireEvent.click(await screen.findByRole('radio', { name: 'Higher' }));
    await vi.waitFor(() => expect(joins(view).at(-1)).toEqual([true, 10]));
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
    expect(screen.queryByText('Flight mode')).toBeNull();
    expect(screen.getByText('Off for a while')).toBeTruthy();
  });
});

// What the network pages show before the PC has told them anything, and when a reading went wrong.
import { act, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { expect, it, vi } from 'vitest';
import { QuickGrid, VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { bars } from '../overview/testing/late.tsx';
import areas from './index.tsx';
import { CablePage } from './CablePage.tsx';
import { FirewallPage } from './FirewallPage.tsx';
import { PortsPage } from './PortsPage.tsx';
import { SpeedPage } from './SpeedPage.tsx';
import { device, mercy, networks, press, savedList } from './testing.ts';
import { UsagePage } from './UsagePage.tsx';
import { WifiPage } from './WifiPage.tsx';

it('has no switch for Wi-Fi while its state is not known: drawn off, it would say that it is off', async () => {
  const view = renderArea(<QuickGrid where="overview" />, { areas, topics: {} });
  const row = await screen.findByRole<HTMLButtonElement>('button', { name: 'Wi-Fi' });
  expect([row.hasAttribute('aria-pressed'), row.disabled]).toEqual([false, false]);
  await act(async () => view.link.tell('net', new VpcError('failed', 'NetworkManager does not answer.')));
  expect(screen.getByRole('button', { name: 'Wi-Fi—' })).toBeTruthy();
  await act(async () => view.link.tell('net', mercy()));
  expect(screen.getByRole('button', { name: /^Wi-Fi.*Home$/ }).getAttribute('aria-pressed')).toBe('true');
});

it.each([['Wi-Fi', WifiPage], ['Firewall', FirewallPage], ['Ports', PortsPage], ['Usage', UsagePage]] as const)(
  '%s of a PC that never answered says so once and draws no bars', async (_, Page) => {
    const view = renderArea(<Page />, { caps: { docker: true }, act: () => { throw new VpcError('offline', 'mercy does not answer.'); } });
    await act(async () => view.link.set({ state: 'offline' }));
    expect(screen.getAllByText(/answer/).map((one) => one.textContent)).toEqual(['mercy does not answer.']);
    expect(await bars()).toEqual([]);
    const retry = vi.spyOn(view.link, 'retry').mockResolvedValue();
    await press('Try now');
    expect(retry).toHaveBeenCalledOnce();
  });

it.each([['Cable ports', CablePage], ['Firewall', FirewallPage], ['Ports', PortsPage], ['Usage', UsagePage], ['Speed test', SpeedPage]] as const)(
  '%s keeps the old values of a PC that went away, says so once and offers to try', async (_, Page) => {
    const view = renderArea(<Page />, {
      act: (id) => (id === 'net.firewall.status' ? { active: false, tables: {}, rules: [], would_close: [] } : { rows: [] }),
      topics: { net: mercy(), netuse: { apps: [], other: { up_bps: 0, down_bps: 0 } }, speed: { phase: 'idle', mbps: 0, bytes: 0 } },
    });
    await act(async () => {});
    await act(async () => view.link.set({ state: 'offline' }));
    expect(screen.getAllByText(/answer/).map((one) => one.textContent)).toEqual([expect.stringMatching(/^mercy does not answer/)]);
    expect(screen.getAllByRole('button', { name: 'Try now' })).toHaveLength(1);
    expect(screen.getAllByText('Home').length).toBeGreaterThan(0);
  });

it('nothing that needs the PC can be pressed while it does not answer, and the figures say of when they are', async () => {
  const topics = { net: mercy({ devices: [device({ rx_bps: 9e6 })] }), net_saved: savedList(), wifi: networks, netuse: { apps: [], other: { up_bps: 0, down_bps: 0 } }, speed: { phase: 'idle', mbps: 0, bytes: 0 } };
  const gone = async (Page: () => ReactNode) => {
    const view = renderArea(<Page />, { act: () => ({ rows: [] }), topics });
    await act(async () => {});
    await act(async () => view.link.set({ state: 'offline', lastSeen: new Date(2026, 11, 24, 9, 41).getTime() }));
    return view;
  };
  const wifi = await gone(WifiPage);
  expect(screen.getAllByRole<HTMLButtonElement>('button').filter((one) => !one.matches(':disabled')).map((one) => one.textContent)).toEqual(['Try now']);
  await act(async () => wifi.link.set({ state: 'ready' }));
  expect(screen.getByRole('button', { name: 'Scan' }).matches(':disabled')).toBe(false);
  wifi.unmount();
  const usage = await gone(UsagePage);
  expect([screen.queryByRole('heading', { name: 'Now' }), screen.getByRole('heading', { name: /^At (24 Dec.*, )?09:41$/ }) !== null]).toEqual([null, true]);
  usage.unmount();
  await gone(SpeedPage);
  expect([screen.queryByRole('button', { name: 'Run' }), screen.queryByText(/using its line now/)]).toEqual([null, null]);
});

it('a field in which he writes keeps the cursor and the keyboard when the PC goes away, until he leaves it', async () => {
  const { link } = renderArea(<PortsPage />, { act: () => ({ rows: [] }), topics: { net: mercy() } });
  const field = await screen.findByLabelText<HTMLInputElement>('Name or address');
  await act(async () => field.focus());
  await act(async () => link.set({ state: 'offline' }));
  expect(field.matches(':disabled')).toBe(false);
  await act(async () => field.blur());
  expect(field.matches(':disabled')).toBe(true);
  await act(async () => link.set({ state: 'ready' }));
  expect(field.matches(':disabled')).toBe(false);
});

it('asks once more for the network when he wants it, and until then keeps what it has', async () => {
  const view = renderArea(<UsagePage />, { topics: { net: mercy(), netuse: { apps: [], other: { up_bps: 0, down_bps: 0 } } } });
  expect((await screen.findAllByText('Home')).length).toBeGreaterThan(0);
  await act(async () => view.link.tell('net', new VpcError('failed', 'NetworkManager does not answer.')));
  expect(screen.getByText('These values are old.')).toBeTruthy();
  const asked = vi.spyOn(view.link, 'topic');
  await press('Try again');
  expect(asked).toHaveBeenCalledWith('net', { turn: 1 });
  expect(screen.getAllByText('Home').length).toBeGreaterThan(0);
});

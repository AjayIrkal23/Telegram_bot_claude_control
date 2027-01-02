import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { AddressesPage } from './AddressesPage.tsx';
import { CablePage } from './CablePage.tsx';
import { HotspotPage } from './HotspotPage.tsx';
import { device, mercy, networks, savedList } from './testing.ts';
import { VpnPage } from './VpnPage.tsx';
import { WifiPage } from './WifiPage.tsx';

const SENTENCE = 'mercy manages its network with systemd-networkd; that is changed at the PC.';
const topics = { net: mercy({ devices: [device(), device({ iface: 'enp12s0', type: 'ethernet', uuid: 'u-wired', uplink: false })] }), wifi: networks, net_saved: savedList() };
const show = (Page: () => React.ReactNode, nm: boolean) => renderArea(<Page />, { caps: { wifi: true, nm }, act: () => true, topics });

/** Every button and switch that changes something through NetworkManager. */
const CHANGES = /^(Scan|Join a hidden network|Disconnect enp12s0|Change the|Add a VPN|Delete|Start the hotspot|1 min|Off for a while)/;

describe('a PC without NetworkManager only shows its network (contracts 29)', () => {
  it.each([['Wi-Fi', WifiPage], ['Cable ports', CablePage], ['Addresses and DNS', AddressesPage], ['VPN', VpnPage], ['Hotspot', HotspotPage]] as const)(
    '%s says who manages it and offers no change that the PC would refuse',
    async (_, Page) => {
      show(Page, false);
      expect(await screen.findByText(SENTENCE)).toBeTruthy();
      // WARP is a program of its own, not a part of NetworkManager.
      expect(screen.queryAllByRole('switch').map((one) => one.getAttribute('aria-label')).filter((name) => name !== 'Cloudflare WARP')).toEqual([]);
      expect(screen.queryByRole('button', { name: CHANGES })).toBeNull();
    },
  );

  it('keeps what does not go through NetworkManager, and says nothing on a PC that has it', async () => {
    show(AddressesPage, false);
    expect(await screen.findByRole('button', { name: 'Add an entry' })).toBeTruthy();
    show(WifiPage, true);
    expect(await screen.findByRole('button', { name: 'Scan' })).toBeTruthy();
    expect(screen.queryAllByText(SENTENCE)).toHaveLength(1);
  });
});

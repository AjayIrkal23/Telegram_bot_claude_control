import { IconAccessPoint, IconAddressBook, IconArrowsExchange, IconFlame, IconGauge, IconNetwork, IconPlug, IconServer, IconShieldLock, IconWifi } from '@tabler/icons-react';
import type { AreaDef } from '../../core/index.ts';
import { AddressesPage } from './AddressesPage.tsx';
import { CablePage } from './CablePage.tsx';
import { FirewallPage } from './FirewallPage.tsx';
import { HotspotPage } from './HotspotPage.tsx';
import { PortsPage } from './PortsPage.tsx';
import { ProxyPage } from './ProxyPage.tsx';
import { QUICK } from './quick.tsx';
import { SpeedPage } from './SpeedPage.tsx';
import { UsagePage } from './UsagePage.tsx';
import { VpnPage } from './VpnPage.tsx';
import { WifiPage } from './WifiPage.tsx';

const page = (id: string, title: string, icon: AreaDef['icon'], order: number, Page: AreaDef['Page'], words: string, more: Partial<AreaDef> = {}): AreaDef =>
  ({ id, tab: 'settings', group: 'network', title, icon, order, Page, search: [{ label: title, words, path: ['settings', id] }], ...more });

/** The pages under Network. */
const areas: AreaDef[] = [
  page('wifi', 'Wi-Fi', IconWifi, 100, WifiPage, 'wlan wireless password qr join', { needs: ['wifi'], quick: QUICK }),
  page('cable', 'Cable ports', IconPlug, 110, CablePage, 'ethernet lan interface'),
  page('addresses', 'Addresses and DNS', IconAddressBook, 120, AddressesPage, 'ip dns gateway mac hosts dhcp static'),
  page('vpn', 'VPN', IconShieldLock, 130, VpnPage, 'wireguard openvpn warp cloudflare'),
  page('hotspot', 'Hotspot', IconAccessPoint, 140, HotspotPage, 'share internet access point', { needs: ['wifi'] }),
  page('proxy', 'Proxy', IconServer, 150, ProxyPage, 'http socks'),
  page('firewall', 'Firewall', IconFlame, 160, FirewallPage, 'ufw ports allow'),
  page('ports', 'Ports', IconNetwork, 170, PortsPage, 'listening sockets ping'),
  page('usage', 'Usage', IconArrowsExchange, 180, UsagePage, 'traffic data rate history'),
  page('speed', 'Speed test', IconGauge, 190, SpeedPage, 'bandwidth internet speed'),
];
export default areas;

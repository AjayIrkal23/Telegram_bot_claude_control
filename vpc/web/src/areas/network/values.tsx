/** What stands at the end of each row of the settings (KIT.md, AreaDef.Value): a few words from a topic without unlock, or nothing. */
import { useTopic } from '../../core/index.ts';
import { useNet } from './common.tsx';
import type { SavedList, SpeedState } from './types.ts';
import { address4, main, onlyWifi } from './words.ts';

export function WifiValue() {
  const { data } = useNet();
  if (!data?.wifi) return null;
  return data.wifi.enabled ? data.wifi.ssid ?? 'Not connected' : 'Off';
}

export function CableValue() {
  const { data } = useNet();
  const cables = data?.devices.filter((d) => d.type === 'ethernet') ?? [];
  if (!cables.length) return null;
  const connected = cables.filter((d) => d.state.startsWith('connected')).length;
  return connected > 1 ? `${connected} connected` : connected ? 'Connected' : 'None connected';
}

/** How the connection that carries the PC gets its address. */
export function AddressesValue() {
  const port = main(useNet().data);
  const { data } = useTopic<SavedList>('net_saved');
  const row = data?.rows.find((one) => one.uuid === port?.uuid);
  return row ? address4(row.ipv4.method) : null;
}

export function VpnValue() {
  const warp = useNet().data?.warp === 'connected';
  const { data } = useTopic<SavedList>('net_saved');
  if (!data) return null;
  const rows = data.rows.filter((one) => one.type === 'vpn' || one.type === 'wireguard');
  const on = [...rows.filter((one) => one.active).map((one) => one.name), ...(warp ? ['WARP'] : [])];
  return on.length > 1 ? `${on.length} on` : on[0] ?? (rows.length ? 'Off' : 'None');
}

export function HotspotValue() {
  const { data } = useNet();
  if (!data?.wifi) return null;
  if (data.hotspot.active) return 'On';
  return data.wifi.enabled && onlyWifi(data.devices) ? 'Needs a cable' : 'Off';
}

export function ProxyValue() {
  const { data } = useNet();
  return data?.proxy ? { none: 'None', manual: 'Manual', auto: 'Automatic' }[data.proxy.mode] ?? null : null;
}

export function SpeedValue() {
  const { data } = useTopic<SpeedState>('speed');
  if (!data || data.phase === 'idle') return null;
  if (data.phase !== 'done') return 'Running';
  return data.result ? `${Math.round(data.result.down_mbps)} down, ${Math.round(data.result.up_mbps)} up` : null;
}

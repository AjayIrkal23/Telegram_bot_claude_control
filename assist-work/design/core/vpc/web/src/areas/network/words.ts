import { formatBytes, formatRate } from '../../core/index.ts';
import type { Device, Net } from './types.ts';

const INTERNET: Record<string, string> = {
  full: 'Internet works', portal: 'A sign-in page is in the way', limited: 'Local network only', none: 'No network', unknown: 'Internet not checked',
};
export const internet = (word: string): string => INTERNET[word] ?? INTERNET.unknown;

export const band = (freq: number | null): string => (freq === null || freq === 0 ? '' : `${freq < 3000 ? '2.4' : freq < 5925 ? '5' : '6'} GHz`);

/** Whether nothing but Wi-Fi leads out, as the PC decides it before it turns the card off (contracts 10.3, `net.wifi.radio`). */
export const onlyWifi = (devices: Device[]): boolean => devices.filter((d) => d.uplink).every((d) => d.type === 'wifi');

/** The port the way out goes through, else the first that is connected. */
export const main = (net: Net | null): Device | undefined =>
  net?.devices.find((d) => d.uplink) ?? net?.devices.find((d) => d.state.startsWith('connected'));

export const rate = (value: number | null): string => (value === null ? '—' : formatRate(value));
export const amount = (value: number): string => formatBytes(value);

/** What a port is, in words for the list. */
export const kindWord = (type: string): string =>
  ({ wifi: 'Wi-Fi', ethernet: 'Cable', wireguard: 'VPN', tun: 'Tunnel', gsm: 'Mobile' } as Record<string, string>)[type] ?? type;

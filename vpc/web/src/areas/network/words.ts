import { formatBytes, formatRate } from '../../core/index.ts';
import type { Device, Net, Result } from './types.ts';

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

/** A rate of the port in the unit that lines are sold in. */
export const mbit = (bytesPerSecond: number | null): number => Math.round((bytesPerSecond ?? 0) * 8 / 1e5) / 10;

/**
 * What else took a part of a test worth naming: more than 2 Mbit/s and more than a tenth of what the test got in that
 * direction. Null when the figures can stand as they are.
 */
export function shared(result: Result): string | null {
  const worth = (other: number | null | undefined, own: number) => (other && other > Math.max(2, own / 10) ? other : null);
  const down = worth(result.other_down_mbps, result.down_mbps);
  const up = worth(result.other_up_mbps, result.up_mbps);
  const parts = [down && `${down} Mbit/s down`, up && `${up} Mbit/s up`].filter(Boolean);
  return parts.length ? parts.join(' and ') : null;
}

/** What a port is, in words for the list. */
export const kindWord = (type: string): string =>
  ({ wifi: 'Wi-Fi', ethernet: 'Cable', wireguard: 'VPN', tun: 'Tunnel', gsm: 'Mobile' } as Record<string, string>)[type] ?? type;

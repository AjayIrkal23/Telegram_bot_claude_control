import type { Bluetooth } from './types.ts';

/** " MX Keys stops working." before Bluetooth goes off (contracts 10.3, `{note}`), or nothing. */
export function stopsNote(data: Bluetooth | null): string {
  const names = data?.devices.filter((d) => d.connected && (d.icon === 'input-keyboard' || d.icon === 'input-mouse')).map((d) => d.name) ?? [];
  if (!names.length) return '';
  return ` ${names.join(' and ')} ${names.length > 1 ? 'stop' : 'stops'} working.`;
}

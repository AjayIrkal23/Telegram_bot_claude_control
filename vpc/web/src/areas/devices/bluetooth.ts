import type { Bluetooth, BtDevice } from './types.ts';

/** " MX Keys stops working." before Bluetooth goes off (contracts 10.3, `{note}`), or nothing. */
export function stopsNote(data: Bluetooth | null): string {
  const names = data?.devices.filter((d) => d.connected && (d.icon === 'input-keyboard' || d.icon === 'input-mouse')).map((d) => d.name) ?? [];
  if (!names.length) return '';
  return ` ${names.join(' and ')} ${names.length > 1 ? 'stop' : 'stops'} working.`;
}

const nameless = ({ name, address }: BtDevice): boolean => name.replaceAll('-', ':').toUpperCase() === address.toUpperCase();

/** What is near and not paired. In an office dozens send only an address, and by name they would stand before his headphones. */
export function nearby({ devices }: Bluetooth): BtDevice[] {
  return devices.filter((d) => !d.paired).sort((a, b) => Number(nameless(a)) - Number(nameless(b)));
}

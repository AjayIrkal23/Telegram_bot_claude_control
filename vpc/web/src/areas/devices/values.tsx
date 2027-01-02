/** What stands at the end of each row of the settings (KIT.md, AreaDef.Value): a few words from a topic without unlock, or nothing. */
import { useSession, useTopic } from '../../core/index.ts';
import { level } from './sound.ts';
import type { Bluetooth, Camera, Drive, Player, Printer, Sound } from './types.ts';

export function BluetoothValue() {
  const { data } = useTopic<Bluetooth>('bt');
  if (!data?.present) return null;
  const connected = data.devices.filter((d) => d.connected);
  if (!data.powered) return 'Off';
  return connected.length === 1 ? connected[0].name : connected.length ? `${connected.length} connected` : 'On';
}

export function SoundValue() {
  const { data } = useTopic<Sound>('sound');
  const { caps } = useSession();
  return data ? level(data, caps) : null;
}

export function MediaValue() {
  const { data } = useTopic<{ players: Player[] }>('media');
  return ['Playing', 'Paused'].find((status) => data?.players.some((p) => p.status === status)) ?? null;
}

export function PrintersValue() {
  const { data } = useTopic<{ rows: Printer[] }>('printers');
  if (!data) return null;
  const stopped = data.rows.filter((p) => p.state === 'stopped').length;
  return stopped ? `${stopped} stopped` : data.rows.length ? String(data.rows.length) : 'None';
}

export function CamerasValue() {
  const { data } = useTopic<{ rows: Camera[] }>('cameras');
  return data ? String(data.rows.length || 'None') : null;
}

export function DrivesValue() {
  const { data } = useTopic<{ rows: Drive[] }>('drives');
  if (!data) return null;
  return String(data.rows.filter((d) => d.removable && !d.system).length || 'None');
}

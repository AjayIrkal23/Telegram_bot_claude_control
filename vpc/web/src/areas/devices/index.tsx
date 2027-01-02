import { IconBluetooth, IconCamera, IconDeviceUsb, IconMusic, IconPrinter, IconVolume } from '@tabler/icons-react';
import type { AreaDef } from '../../core/index.ts';
import { BluetoothPage } from './BluetoothPage.tsx';
import { CamerasPage } from './CamerasPage.tsx';
import { DrivesPage } from './DrivesPage.tsx';
import { MediaPage } from './MediaPage.tsx';
import { PrintersPage } from './PrintersPage.tsx';
import { BLUETOOTH, SOUND } from './quick.tsx';
import { SoundPage } from './SoundPage.tsx';
import { BluetoothValue, CamerasValue, DrivesValue, MediaValue, PrintersValue, SoundValue } from './values.tsx';

const page = (id: string, title: string, icon: AreaDef['icon'], order: number, Page: AreaDef['Page'], words: string, more: Partial<AreaDef> = {}): AreaDef =>
  ({ id, tab: 'settings', group: 'devices', title, icon, order, Page, search: [{ label: title, words, path: ['settings', id] }], ...more });

/** The pages under Devices that are P10's; displays, mouse and keyboard are the desktop area's. */
const areas: AreaDef[] = [
  page('bluetooth', 'Bluetooth', IconBluetooth, 200, BluetoothPage, 'headphones keyboard mouse pair', { needs: ['bluetooth'], quick: [BLUETOOTH], Value: BluetoothValue }),
  page('sound', 'Sound', IconVolume, 210, SoundPage, 'volume speaker microphone mute output input', { quick: [SOUND], Value: SoundValue }),
  page('media', 'Media', IconMusic, 220, MediaPage, 'play pause music video', { Value: MediaValue }),
  page('printers', 'Printers', IconPrinter, 240, PrintersPage, 'print queue paper', { Value: PrintersValue }),
  page('cameras', 'Cameras', IconCamera, 250, CamerasPage, 'webcam photo picture', { needs: ['camera'], Value: CamerasValue }),
  page('drives', 'Drives', IconDeviceUsb, 260, DrivesPage, 'usb disk stick eject mount', { Value: DrivesValue }),
];
export default areas;

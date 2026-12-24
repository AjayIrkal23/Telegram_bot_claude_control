import type { SettingRow } from '../types/registry.ts';

/** What the two PCs look like in tests and pictures: as measured on 23 December, with invented names. */
export const CAPS: Record<string, Record<string, boolean | string | string[]>> = {
  mercy: {
    wifi: true, bluetooth: true, sound_out: true, camera: true, mutter: true, x11: false, face_guard: true, extension: true, warp: true, rtc: true,
    docker: true, pm2: false, claude: true, desktop: true, own: true, wake: ['girni'],
  },
  girni: {
    wifi: false, bluetooth: false, sound_out: false, camera: false, mutter: false, x11: true, face_guard: false, extension: false, warp: false,
    rtc: true, docker: true, pm2: true, claude: true, desktop: true, own: false, wake: false,
  },
};

const GB = 1024 ** 3;
const MB = 1024 ** 2;

let beat = 0;
const wobble = () => 0.75 + 0.35 * Math.sin((beat += 1) / 3) ** 2;

export const live = (shared: boolean) => (shared ? {
  cpu: { pct: 34, cores: [30, 38], mhz: 3400, load: [9, 8, 8], temp_c: 58 }, mem: { total: 125 * GB, used: 71 * GB, swap_total: 0, swap_used: 0, pressure: 0 },
  gpu: [{ name: 'RTX A5000', util: 22, mem_used: 9 * GB, mem_total: 24 * GB, temp_c: 55, watts: 90, fan_pct: 30 }], disk: { read_bps: 0, write_bps: 0 },
  net: { rx_bps: 11.4 * MB * wobble(), tx_bps: 6.2 * MB * wobble() }, uptime_s: 1_900_000,
} : {
  cpu: { pct: 12, cores: [10, 14], mhz: 4100, load: [2, 2, 1], temp_c: 41 }, mem: { total: 30 * GB, used: 14.2 * GB, swap_total: 8 * GB, swap_used: 0, pressure: 0 },
  gpu: [], disk: { read_bps: 0, write_bps: 0 }, net: { rx_bps: 2.1 * MB * wobble(), tx_bps: 0.3 * MB * wobble() }, uptime_s: 86_000,
});

const now = () => Math.round(Date.now() / 1000);

export const topics = (shared: boolean): Record<string, unknown> => ({
  live: () => live(shared),
  identity: { os: 'Ubuntu', kernel: '', cpu: '', threads: 16, ram_total: 30 * GB, gpus: [], boot_at: now() - 86_000, reboot_required: [] },
  sessions: { rows: [{ id: '2', user: shared ? 'docketrun' : 'mercy', type: shared ? 'x11' : 'wayland', state: 'active', remote: false, locked: false, idle_s: 180 }] },
  devices: () => ({
    browser_door: true,
    rows: [
      { id: 'a1b2c3d4e5f60718', label: 'Ajay\'s phone', door: 'tg', phone: true, origin: 'https://pc.docketrun.in', browser: null, last_used: now(), this: true },
      { id: '91b2c3d4e5f60719', label: 'Chrome on Windows', door: 'web', phone: false, origin: 'https://pc.docketrun.in', browser: 'Chrome on Windows', last_used: now() - 7200, this: false },
      { id: '71b2c3d4e5f60720', label: 'The laptop with the long name in the living room', door: 'tg', phone: false, origin: 'https://pc.docketrun.in', browser: null, last_used: now() - 86_400 * 9, this: false },
    ],
  }),
  jobs: { rows: [] },
  procs: { total: 3, rows: [{ pid: 4242, name: 'firefox', protect: null }, { pid: 77, name: '<img src=x onerror=alert(1)>' }] },
  services: { failed: 0, rows: [{ unit: 'bluetooth.service', desc: 'Bluetooth service' }, { unit: 'cups.service', desc: 'CUPS Scheduler' }] },
  containers: { rows: [] },
  apps: { rows: [{ id: 'firefox.desktop', name: 'Firefox', running: true, autostart: false }, { id: 'org.gnome.Nautilus.desktop', name: 'Files', running: false, autostart: false }] },
  net_saved: { rows: [{ uuid: 'u1', name: 'Home 5G', type: 'wifi' }], hosts: [] },
  bt: { present: !shared, powered: true, discoverable: false, pairable: false, scanning: false, devices: [{ address: 'AA', name: 'MX Keys', connected: true, paired: true, battery: 80 }] },
});

/** One row of every kind (contracts 10.5). */
export const ROWS: SettingRow[] = [
  { id: 'a.motion', label: 'Animations', kind: 'toggle', value: true },
  { id: 'style', label: 'Style', kind: 'choice', value: 'default', options: [{ v: 'default', label: 'Light' }, { v: 'prefer-dark', label: 'Dark' }] },
  { id: 'night.warmth', label: 'Warmth', kind: 'slider', value: 2700, min: 1700, max: 4700, step: 100, unit: 'K' },
  { id: 'a.text', label: 'Text size', kind: 'number', value: 1, min: 0.5, max: 3, step: 0.05, rev: true, hint: 'Goes back in 60 s unless you keep it' },
  { id: 'overview_key', label: 'Overview key', kind: 'text', value: 'Super_L' },
  { id: 'sources', label: 'Keyboard layouts', kind: 'list', value: ['us', 'in'], options: [{ v: 'us', label: 'English (US)' }, { v: 'in', label: 'Hindi' }, { v: 'de', label: 'German' }], tap: true },
  { id: 'history.clear', label: 'Clear the list of recent files', kind: 'action', value: null, tap: true },
  { id: 'calibrate', label: 'Calibrate', kind: 'info', value: 'use the live screen' },
  { id: 'touchpad', label: 'Touchpad', kind: 'toggle', value: false, absent: 'This PC has no touchpad.' },
  { id: 'rdp', label: 'Desktop sharing', kind: 'toggle', value: false, act: { id: 'sys.sharing', arg: 'on', args: { service: 'rdp' } } },
];

export const INDEX = ROWS.map(({ id, label }) => ({ id, label, panel: 'accessibility', words: id === 'a.motion' ? 'motion effects' : '' }));

export const acts: Record<string, unknown> = {
  'settings.list': ROWS,
  'settings.index': INDEX,
  'power.impact': { running: [], users: [] },
  'vpc.audit': { rows: [], more: false },
};

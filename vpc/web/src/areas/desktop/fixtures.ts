// What a PC would answer, for the tests of this area (names invented).
import type { SettingRow } from '../../core/index.ts';
import type { App, Displays, Guard, Monitor, Win } from './types.ts';

export const SCALES = [1, 1.25, 1.5, 2];
export const monitor = (connector: string, name: string, x: number, primary = false, over: Partial<Monitor> = {}): Monitor => ({
  connector, vendor: 'V', product: name, serial: connector, name,
  modes: [{ id: '1920x1080@60.000', w: 1920, h: 1080, hz: 60, scales: SCALES }, { id: '1920x1080@100.000', w: 1920, h: 1080, hz: 100, scales: SCALES },
    { id: '1280x720@60.000', w: 1280, h: 720, hz: 60, scales: [1] }],
  mode: '1920x1080@60.000', x, y: 0, scale: 1, transform: 0, primary, enabled: true, ...over,
});

export const DISPLAYS: Displays = {
  serial: 1, layout_mode: 1, night: false, dnd: false, settings_rev: 'a',
  monitors: [monitor('HDMI-3', 'TCL', 0), monitor('DP-4', 'Samsung', 1920, true), monitor('HDMI-2', 'LG', 3840)],
};

export const APPS: { rows: App[] } = {
  rows: [{ id: 'org.gnome.Calculator.desktop', name: 'Calculator', running: true, autostart: false },
    { id: 'firefox_firefox.desktop', name: 'Firefox', running: false, autostart: true }],
};
export const PERMISSIONS = {
  portal: [{ app: 'snap.firefox', table: 'devices', id: 'camera', allow: true }],
  snap: [{ snap: 'firefox', plug: 'removable-media', connected: false }],
};
export const WINDOWS: { rows: Win[] } = {
  rows: [{ id: 11, title: '<img src=x onerror=alert(1)> Draft', app: 'org.gnome.Calculator.desktop', pid: 1, monitor: 0, focused: true, minimized: false }],
};
export const GUARD: Guard = { state: 'locked', reason: 'nobody', since: 1_700_000_000, paused_until: null, camera: 'ok', faces: [{ name: 'ajay', score: 0.91 }] };

const row = (id: string, label: string, kind: SettingRow['kind'], value: unknown, more: Partial<SettingRow> = {}): SettingRow => ({ id, label, kind, value, ...more });
export const ROWS: Record<string, SettingRow[]> = {
  keyboard: [
    row('sources', 'Keyboard layouts', 'list', ['us'], { options: [{ v: 'us', label: 'English (US)' }], tap: true }),
    row('custom', 'Your own shortcuts', 'list', [{ name: 'Calc', command: 'gnome-calculator', binding: '<Super>c' }], { tap: true }),
    row('shortcuts.wm.close', 'Close window', 'list', ['<Super>q', ''], { tap: true }),
    row('shortcuts.shell.toggle-overview', 'Show the overview', 'list', [''], { tap: true }),
  ],
  notifications: [
    row('dnd', 'Do not disturb', 'toggle', false),
    row('app.org-gnome-nautilus.enable', 'Files: notifications', 'toggle', true),
    row('app.org-gnome-nautilus.sound', 'Files: sound', 'toggle', true),
  ],
  apps: [row('default.browser', 'Web browser', 'choice', 'firefox_firefox.desktop', {
    options: [{ v: 'firefox_firefox.desktop', label: 'Firefox' }, { v: 'org.gnome.Calculator.desktop', label: 'Calculator' }],
    act: { id: 'apps.default', arg: 'id', args: { type: 'browser' } },
  })],
  displays: [row('night.on', 'Night light', 'toggle', false)],
};

/** Answers `settings.list` with the rows above; everything else with `more`. */
export const answers = (more: Record<string, unknown> = {}) => (id: string, args: any) =>
  (id === 'settings.list' ? ROWS[args.panel] ?? [] : more[id]);

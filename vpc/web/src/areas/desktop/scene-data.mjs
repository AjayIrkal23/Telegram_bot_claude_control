// Data for the pictures of the desktop's pages: long names, many rows, absent things.
const LONG = 'A very long name of a program that nobody has thought of shortening at all, version 12';
const row = (id, label, kind, value, more = {}) => ({ id, label, kind, value, ...more });
const options = (...pairs) => pairs.map((v) => ({ v, label: v }));

export const panels = {
  mouse: [
    row('left', 'Left-handed', 'toggle', false, { hint: 'The main button moves to the right one.', tap: true }),
    row('speed', 'Pointer speed', 'slider', 0.25, { min: -1, max: 1, step: 0.05 }),
    row('accel', 'Acceleration', 'choice', 'default', { options: options('default', 'flat') }),
    row('touchpad', 'Touchpad', 'info', 'mercy has no touchpad.'),
  ],
  keyboard: [
    row('sources', 'Keyboard layouts', 'list', ['us', 'in+kan'], { options: [{ v: 'us', label: 'English (US)' }, { v: 'in+kan', label: 'Kannada (KaGaPa, phonetic) with a very long description' }] }),
    row('per_window', 'A layout for each window', 'toggle', false),
    row('overview_key', 'Key that opens the overview', 'choice', 'Super', { options: options('Super') }),
    row('delay', 'Delay before repeating', 'slider', 500, { min: 100, max: 2000, step: 50, unit: 'ms' }),
    row('custom', 'Your own shortcuts', 'list', [{ name: LONG, command: '/usr/bin/python3 -I /opt/a/very/long/folder/of/the/application/server.py --config=/etc/docketrun/config.yaml', binding: '<Super><Control><Alt><Shift>Page_Up' }]),
    ...Array.from({ length: 40 }, (_, i) => row(`shortcuts.wm.a${i}`, i ? `Move the window to workspace ${i}` : `${LONG}: move the window one workspace to the left and go along`, 'list', ['<Super><Control><Shift>Page_Up', '<Control><Alt>Left'])),
  ],
  region: [
    row('ntp', 'Set the clock by itself', 'toggle', true, { act: { id: 'sys.ntp', arg: 'on' } }),
    row('time', 'Date and time', 'text', '2026-12-23T10:00', { hint: 'As 2026-12-23T10:00', act: { id: 'sys.time', arg: 'iso' } }),
    row('timezone', 'Time zone', 'text', 'America/Argentina/ComodRivadavia', { act: { id: 'sys.timezone', arg: 'zone' } }),
    row('autotz', 'Time zone by itself', 'toggle', false, { absent: 'A server keeps its time zone.' }),
    row('clock24', '24-hour clock', 'toggle', true),
    row('language', 'Language', 'choice', 'en_US.utf8', { options: options('en_US.utf8'), hint: 'From the next sign-in.' }),
    row('formats', 'Formats', 'choice', 'en_IN.utf8', { options: options('en_IN.utf8') }),
  ],
  about: [
    row('about.os', 'Operating system', 'info', 'Ubuntu 26.04'),
    row('about.gpu', 'Graphics', 'info', 'NVIDIA Corporation GA106 [GeForce RTX 3050], Advanced Micro Devices, Inc. [AMD/ATI] Raphael (rev c5)'),
    row('about.model', 'Model', 'info', 'Micro-Star International Co., Ltd. PRO B650M-A WIFI (MS-7D77)'),
  ],
  appearance: [
    row('style', 'Style', 'choice', 'prefer-dark', { options: [{ v: 'default', label: 'Light' }, { v: 'prefer-dark', label: 'Dark' }] }),
    row('wallpaper', 'Background picture', 'choice', '/usr/share/backgrounds/a-very-long-file-name-of-a-picture.png', { options: [{ v: '/usr/share/backgrounds/a-very-long-file-name-of-a-picture.png', label: 'a very long file name of a picture' }] }),
  ],
  dock: [row('dock', 'Dock', 'toggle', true, { tap: true }), row('dock.side', 'Position', 'choice', 'LEFT', { options: options('LEFT') })],
  multitasking: [row('ws.count', 'Number of workspaces', 'number', 4, { min: 1, max: 36 })],
  search: [row('search.folders', 'Folders that are searched', 'list', ['$HOME', '/a/very/long/folder/name/that/goes/on/and/on'])],
  accessibility: Array.from({ length: 30 }, (_, i) => row(`a.${i}`, i ? `Sticky keys: beep when a modifier is held, ${i}` : LONG, 'toggle', i % 2 === 0, { hint: 'Binds only apps that ask the portal.' })),
  privacy: [
    row('lock', 'Lock the screen by itself', 'toggle', false, { tap: true }),
    row('camera', 'Camera', 'toggle', true, { hint: 'Binds only apps that ask the portal.' }),
    row('history.clear', 'Clear the recent files', 'action', null, { tap: true }),
    row('security', 'Device security', 'info', 'HSI:1!'),
  ],
  sharing: [row('name', 'Name of this PC', 'text', 'mercy', { act: { id: 'sys.hostname', arg: 'pretty' } }), row('rdp', 'Remote desktop', 'toggle', false, { act: { id: 'sys.sharing', arg: 'on', args: { service: 'rdp' } } })],
  color: [row('color.0', `Samsung Electric Company LS24C33xG with a long name: profile`, 'choice', '/p/1', { options: [{ v: '/p/1', label: 'Samsung Electric Company 24" (EDID profile)' }], act: { id: 'color.set', arg: 'profile', args: { device: '/d' } } }), row('color.calibrate', 'Calibrate or import a profile', 'info', 'Only a window on the PC can do this: use the live screen.')],
  accounts: [row('accounts', 'Accounts', 'info', 'Google: a.very.long.address.of.somebody@a-very-long-domain-name.example.com'), row('accounts.add', 'Add an account', 'info', 'Only a window on the PC can do this: use the live screen.')],
  displays: [row('night.on', 'Night light', 'toggle', true), row('night.warmth', 'Colour temperature', 'slider', 2700, { min: 1700, max: 4700, step: 100, unit: 'K', hint: 'Lower is warmer.' }), row('brightness', 'Brightness', 'info', 'Needs ddcutil, which is not installed.')],
  notifications: [
    row('dnd', 'Do not disturb', 'toggle', false), row('lockscreen', 'Show on the lock screen', 'toggle', true), row('sounds', 'System sounds', 'toggle', true),
    row('forward', 'Send notifications to your chat', 'toggle', false, { act: { id: 'notify.forward', arg: 'on' } }),
    ...['enable', 'sound', 'banners', 'expand', 'lock', 'details'].map((part) => row(`app.org-gnome-nautilus.${part}`, `Files: ${part === 'enable' ? 'notifications' : part}`, 'toggle', true)),
    row('app.long.enable', `${LONG}: notifications`, 'toggle', true),
  ],
  apps: [row('default.browser', 'Web browser', 'choice', 'firefox_firefox.desktop', { options: [{ v: 'firefox_firefox.desktop', label: LONG }, { v: 'org.gnome.Calculator.desktop', label: 'Calculator' }], act: { id: 'apps.default', arg: 'id', args: { type: 'browser' } } })],
};

const monitor = (connector, name, x, over = {}) => ({
  connector, vendor: 'V', product: name, serial: connector, name, mode: '1920x1080@60.000', x, y: 0, scale: 1, transform: 0, primary: false, enabled: true,
  modes: [{ id: '1920x1080@60.000', w: 1920, h: 1080, hz: 60, scales: [1, 1.25, 1.5, 2] }], ...over,
});
export const displays = {
  serial: 1, layout_mode: 1, night: true, dnd: false, settings_rev: 'a',
  monitors: [monitor('HDMI-3', 'TCL with a very long name of a monitor', 0), monitor('DP-4', 'Samsung', 1920, { primary: true }), monitor('HDMI-2', 'LG', 3840), monitor('VGA-1', 'VGA', 0, { enabled: false })],
};
export const apps = {
  rows: Array.from({ length: 30 }, (_, i) => ({ id: `org.example.app${i}.desktop`, name: i ? `App number ${i}` : LONG, running: i % 5 === 0, autostart: i % 3 === 0 })),
};
export const permissions = {
  portal: [{ app: 'org.example.app0', table: 'background', id: 'background', allow: true }, { app: 'org.example.app0', table: 'devices', id: 'camera', allow: false }],
  snap: [{ snap: 'a-very-long-snap-name-here', plug: 'removable-media-with-a-very-long-plug-name', connected: true }],
};
export const windows = {
  rows: [
    { id: 1, title: `${LONG} — a very long title of a window that goes on`, app: 'org.example.app0.desktop', pid: 2, monitor: 0, focused: true, minimized: false },
    { id: 2, title: 'Notes', app: '', pid: 3, monitor: 2, focused: false, minimized: true },
  ],
};
export const guard = { state: 'locked', reason: 'Nobody has been seen in front of the camera for a long while', since: 1_700_000_000, paused_until: 1_700_003_600, camera: 'ok', faces: [{ name: 'a person with a very long name indeed', score: 0.91 }, { name: 'unknown', score: 0.2 }] };
export const clip = `${'A long line of the clipboard without any end to it, '.repeat(8)}\n${'x'.repeat(300)}`;

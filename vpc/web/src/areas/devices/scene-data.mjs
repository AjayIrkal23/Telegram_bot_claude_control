// What the PCs send to the device pages in pictures, with the longest names that can come.
const LONG = 'A device with a very long name that somebody else has chosen for it';

export const bt = {
  present: true, powered: true, discoverable: false, pairable: false, scanning: true,
  devices: [
    { address: 'AA:00:00:00:00:01', name: 'A headset with a very long name of the maker', icon: 'audio-headset', paired: true, trusted: true, connected: true, rssi: null, battery: 80 },
    { address: 'AA:00:00:00:00:02', name: 'MX Keys', icon: 'input-keyboard', paired: true, trusted: true, connected: true, rssi: null, battery: null },
    { address: 'AA:00:00:00:00:03', name: LONG, icon: 'phone', paired: false, trusted: false, connected: false, rssi: -88, battery: null },
  ],
};
const endpoint = (over) => ({
  ref: 'alsa_output.pci-0000_10_00.6.analog-stereo', name: 'Ryzen HD Audio Controller Analog Stereo', volume: 1.0, balance: -0.25, mute: false, default: true, hardware: true,
  ports: [{ ref: 'line', name: 'Line Out', available: true }, { ref: 'phones', name: 'Headphones', available: false }], port: 'line', ...over,
});
export const sound = {
  server: 'PulseAudio (on PipeWire 1.6.2)', overamp: true,
  sinks: [endpoint({}), endpoint({ ref: 'hdmi', name: 'GA107 High Definition Audio Controller Digital Stereo (HDMI)', default: false, volume: 0.4 })],
  sources: [endpoint({ ref: 'mic', name: 'USB Camera Analog Stereo', volume: 0.0, mute: true, ports: [] })],
  streams: [{ index: 1, app: 'A program with a very long name that plays something', sink: 'hdmi', volume: 0.5, mute: false }],
  cards: [{ ref: 'card', name: 'Radeon High Definition Audio Controller', profile: 'output:hdmi-stereo', profiles: [{ ref: 'output:hdmi-stereo', name: 'Digital Stereo (HDMI) Output', available: true }] }],
};
export const media = {
  players: [{
    player: 'org.mpris.MediaPlayer2.test', name: 'Chromium with a long name of its own window', status: 'Playing', title: 'A very long title of a video that somebody uploaded, with many words in it',
    artist: 'First Artist, Second Artist, Third Artist', position_ms: 4_000_000, length_ms: 7_200_000, volume: 0.6, can: { next: true, previous: true, seek: true, pause: true },
  }],
};
export const printers = {
  rows: [
    { name: 'TVSE-LP-46-Dlite-U-1', state: 'stopped', reason: 'Unplugged or turned off, and a much longer reason that CUPS writes over two lines of its output', default: false, jobs: [] },
    { name: 'IT4R', state: 'printing', reason: '', default: true, jobs: [{ id: 'IT4R-128', title: 'a-very-long-file-name-of-a-scanned-invoice-from-december-2026-final.pdf', user: 'mercy', size: 1024 }] },
  ],
};
export const cameras = { rows: [{ id: 'usb-XC-TECH_USB_Camera_20250413.1607-video-index0', name: 'USB Camera: USB Camera with a long name' }] };
const drive = (over) => ({ id: 'by-id-usb-sda1', name: 'A USB stick with a long label', bus: 'usb', size: 64 * 1024 ** 3, fs: 'vfat', mounted_at: '/media/mercy/A USB stick with a long label', removable: true, ejectable: true, poweroff: true, locked: false, system: false, ...over });
export const drivesOpen = {
  rows: [drive({ id: 'by-id-open', name: 'An encrypted stick that is open already, with a long label', fs: 'crypto_LUKS', mounted_at: null }),
    drive({ id: 'by-id-blank', name: 'SanDisk Ultra Fit sdb', fs: '', mounted_at: null })],
};
export const drives = {
  rows: [drive({}), drive({ id: 'by-id-luks', name: 'Encrypted', locked: true, mounted_at: null, fs: 'crypto_LUKS' }),
    ...Array.from({ length: 8 }, (_, i) => drive({ id: `by-id-sys-${i}`, name: `Predator SSD GM7 512GB nvme0n1p${i}`, bus: 'nvme', removable: false, system: true, mounted_at: '/var/lib/docker/volumes/very/long/path' }))],
};

/** Names in one piece, as CUPS, BlueZ and programs give them: no place to break a line. And what is rare: many devices without a name, a blocked one. */
const PIECE = 'HP_LaserJet_Pro_MFP_of_the_second_floor_beside_the_kitchen';
const near = Array.from({ length: 14 }, (_, i) => ({ address: `AA:00:00:00:01:${10 + i}`, name: `AA-00-00-00-01-${10 + i}`, icon: '', paired: false, trusted: false, connected: false, rssi: i % 3 ? -60 - i : null, battery: null }));
const piece = (over) => ({ ...endpoint({}), name: 'alsa_output.usb-Generic_USB_Audio_Device_202106-00.analog-stereo', ...over });
export const pieces = {
  bt: { ...bt, scanning: false, devices: [...near, { ...bt.devices[0], name: PIECE, connected: false, blocked: true }, { ...bt.devices[2], name: `Buds_${PIECE}` }] },
  sound: {
    ...sound, sinks: [piece({ volume: 1.4 }), piece({ ref: 'b', default: false, mute: true })], sources: [piece({ ref: 'mic', name: 'alsa_input.usb-XC-TECH_USB_Camera_20250413.1607-02.analog-stereo' })],
    streams: [{ ...sound.streams[0], app: 'electron_app_with_one_very_long_word_as_its_own_name', sink: 'gone' }], cards: [{ ...sound.cards[0], name: PIECE }],
  },
  media: { players: [{ ...media.players[0], name: PIECE, title: `https://example.org/${PIECE}/index.m3u8`, artist: '' }, { ...media.players[0], player: 'b', name: 'VLC', status: 'Stopped', title: '', artist: '', length_ms: 0, volume: null }] },
  printers: { rows: [{ ...printers.rows[1], name: PIECE, state: 'idle', default: false, jobs: [{ id: `${PIECE}-128`, title: `${PIECE}.pdf`, user: 'mercy', size: 1024 }, { id: `${PIECE}-129`, title: `${PIECE}-129`, user: 'mercy', size: 0 }] }] },
  cameras: { rows: [{ id: 'a', name: PIECE }, { id: 'b', name: 'OBS_Virtual_Camera' }] },
  drives: { rows: [drive({ name: PIECE, mounted_at: `/media/mercy/${PIECE}` }), drive({ id: 'closed', name: 'SCANS', bus: '', fs: 'exfat', mounted_at: null, poweroff: false })] },
};

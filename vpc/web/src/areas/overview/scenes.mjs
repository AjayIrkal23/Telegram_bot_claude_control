// Overview and its pages of one figure, in every state, with the longest texts that can come (ui-shell.md 2.1).
const GB = 1024 ** 3;
const MB = 1024 ** 2;

const gpu = (name, util, mine) => ({
  name, util, mem_used: 9.4 * GB, mem_total: 24 * GB, temp_c: 71, watts: 182, fan_pct: 55,
  ...(mine ? { procs: [{ pid: 4233, name: 'gnome-shell', mem: 158 * MB }, { pid: 9120, name: 'python3-with-a-very-long-name-that-goes-on', mem: 12 * GB }] } : {}),
});
const live = (cores, gpus) => () => ({
  cpu: { pct: 47, cores: Array.from({ length: cores }, (_, i) => (i * 37) % 101), mhz: 5299, load: [15.36, 14.96, 14.89], temp_c: 94 },
  mem: { total: 125.5 * GB, used: 101.2 * GB, swap_total: 19 * GB, swap_used: 8.2 * GB, pressure: 12.34 },
  gpu: gpus, disk: { read_bps: 512 * MB, write_bps: 133 * MB }, net: { rx_bps: 112 * MB, tx_bps: 98 * MB }, uptime_s: 2_000_000,
});
const slow = {
  disks: [
    { mount: '/', fs: 'ext4', total: 465 * GB, used: 431 * GB, avail: 10 * GB },
    { mount: '/media/ajay/Backup of the whole server from the old building 2025', fs: 'fuseblk', total: 3726 * GB, used: 3600 * GB, avail: 126 * GB },
  ],
  temps: [{ label: 'CPU Tctl', c: 94.2 }, { label: 'NVMe Composite', c: 43.9 }, { label: 'mt7921_phy0', c: 54 }],
  fans: [{ label: 'FRNT_FAN1', rpm: 12000 }, { label: 'Graphics card fan', pct: 55 }],
  smart: [{ dev: 'nvme0', used_pct: 87, spare_pct: 9, media_errors: 12, warning: true }], power_w: 1510, claude_sessions: 12,
  course: Array.from({ length: 100 }, (_, i) => 22 + 14 * Math.sin(i / 7) + 9 * Math.sin(i * 1.9) + (i > 58 && i < 71 ? 38 : 0)),
};
const identity = { os: 'Ubuntu 26.04', kernel: '7.0.0', cpu: 'AMD Ryzen 7 7700X 8-Core Processor', threads: 16, ram_total: 30 * GB, gpus: [], boot_at: 1_790_000_000, reboot_required: ['libc6', 'dbus'] };
const updates = { apt: Array.from({ length: 171 }, (_, i) => ({ name: `package-${i}`, from: '1.0', to: '1.1', security: i < 2 })), snap: [], firmware: [], reboot_required: [], auto: true, listed_at: 1_790_000_000 };
const proc = (name, user, cpu, rss, i) => ({ pid: 2867545 - i, start: i, name, user, cpu, rss: rss * GB, ppid: 1, nice: 0, unit: '', own: true });
const busy = [
  proc('DOCKET-Flask_Application-5001', 'docketrun', 191, 13.5, 0), proc('python3-with-a-very-long-name-that-goes-on-and-on-without-a-space', 'a-user-with-a-long-name', 88, 6.1, 1),
  proc('chrome', 'mercy', 41, 1.2, 2), proc('mongod', 'mongodb', 22, 3.4, 3), proc('gnome-shell', 'mercy', 12, 0.4, 4), proc('claude', 'mercy', 9, 0.8, 5), proc('postgres', 'postgres', 6, 0.2, 6),
  proc('Xorg', 'root', 3, 0.1, 7), proc('dockerd', 'root', 2, 0.1, 8), proc('systemd', 'root', 1, 0.1, 9),
];
/** The PC sends as many as the page asks for, sorted by what it asks. */
const procs = (pc) => {
  const { sort, top = 10 } = pc.heard.findLast((message) => message.topic === 'procs')?.args ?? {};
  return { total: 1189, rows: (sort === 'mem' ? busy.toSorted((a, b) => b.rss - a.rss) : busy).slice(0, top) };
};
const jobs = { rows: [{ id: 'j1', title: 'Upgrade all packages of this computer', kind: 'pkg.apt.upgrade', state: 'running', progress: 0.43, line: 'Unpacking libgnome-desktop-4-2 (44.5-1) over (44.4-1)', started: 1_790_000_000, root: true }] };

const settings = [{ id: 'power.mode', label: 'Power mode', kind: 'choice', value: 'power-saver', options: [{ v: 'power-saver', label: 'Power saver' }], act: { id: 'power.profile', arg: 'name' } }];
// What the quick switches of the other areas read.
const sink = { ref: 's1', name: 'Speakers', volume: 0.62, mute: false, default: true, ports: [], port: null };
const switches = {
  sound: { server: 'PipeWire', sinks: [sink], sources: [], streams: [], cards: [], overamp: false },
  net: {
    devices: [], wifi: { enabled: true, iface: 'wlp2s0', ssid: 'The network with a long name 5G', signal: 78, bitrate: 433, freq: 5180 },
    connectivity: 'full', warp: null, proxy: null, hotspot: { active: false, ssid: null },
  },
  displays: { serial: 1, monitors: [], layout_mode: 1, night: true, dnd: false },
};
const guard = (state) => ({ state, reason: null, since: 1_790_000_000, paused_until: null, camera: 'Webcam C920', faces: [] });
const data = (cores, gpus) => ({
  ...switches, live: live(cores, gpus), slow, identity, updates, procs, services: { rows: [], failed: 3 }, jobs, guard: guard('locked'),
});
// mercy is a desktop without a board controller: no figure of the power that a server draws.
const mercy = { ...data(16, [gpu('NVIDIA GeForce RTX 3050', 3, true), gpu('AMD Radeon graphics', 12, false)]), slow: { ...slow, power_w: undefined } };
const both = () => ({
  mercy: { topics: mercy, acts: { 'settings.list': settings } },
  girni: { topics: data(64, [gpu('NVIDIA RTX A5000', 98, true), gpu('NVIDIA A2', 7, true), gpu('NVIDIA A2', 0, false)]), acts: { 'settings.list': settings } },
});
const at = (pc, ...rest) => ({ door: 'tg', path: [pc, 'overview', ...rest], pcs: both() });
const quiet = { ...switches, live: live(16, []), slow: { ...slow, disks: [], temps: [], fans: [], smart: [], power_w: undefined, claude_sessions: 0 }, identity: { ...identity, reboot_required: [] }, updates: { ...updates, apt: [] }, procs: { total: 0, rows: [] }, services: { rows: [], failed: 0 }, jobs: { rows: [] }, guard: guard('armed') };
// The usual day: one thing to do.
const one = () => ({
  ...quiet, slow: { ...quiet.slow, disks: [{ mount: '/', fs: 'ext4', total: 465 * GB, used: 284 * GB, avail: 157 * GB }] }, procs,
  updates: { ...updates, apt: Array.from({ length: 147 }, (_, i) => ({ name: `package-${i}`, from: '1.0', to: '1.1', security: i < 18 })) },
});
const error = { code: 'failed', msg: 'Something went wrong on mercy. The log of vpc-agent says what.' };
/** Figures that come once, so that nothing newer covers the failure that follows. */
const once = (topics) => ({ ...topics, live: topics.live() });
/** A topic that was read and fails afterwards: the old figures stay, marked as old. */
const failing = (topic) => async ({ page, pcs }) => {
  await page.waitForTimeout(600);
  const sub = pcs.mercy.heard.findLast((message) => message.t === 'sub' && message.topic === topic);
  pcs.mercy.send({ t: 'res', id: sub.id, ok: false, ...error });
};
const fails = failing('live');
/** Nothing has come yet, also not for the quick switches: the stage would answer those by itself. */
const nothing = Object.fromEntries(['live', 'slow', 'identity', 'updates', 'procs', 'services', 'jobs', 'bt', 'sound', 'net', 'displays', 'guard'].map((topic) => [topic, undefined]));
const hot = { ...gpu('NVIDIA GeForce RTX 3050', 97, true), temp_c: 96 };

export const scenes = [
  { name: 'overview', set: at('mercy'), wait: 1500 },
  { name: 'overview-girni', set: at('girni'), wait: 1500 },
  { name: 'overview-one', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { topics: one() } } }, wait: 2500 },
  { name: 'overview-quiet', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { topics: quiet, caps: { claude: false } } } }, wait: 1200 },
  { name: 'overview-stale', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { topics: once(one()) } } }, wait: 900, do: fails },
  { name: 'overview-disk-stale', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { topics: one() } } }, wait: 900, do: failing('slow') },
  { name: 'overview-hot', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { topics: { ...one(), updates: quiet.updates, live: live(16, [hot]) } } } }, wait: 900 },
  // What the registry opens to a locked phone, so that the picture has the values that a PC would send, not bars that never end.
  { name: 'overview-locked-telegram', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { unlocked: false, topics: { ...switches, slow } } } }, wait: 800 },
  { name: 'overview-locked', set: { path: ['mercy', 'overview'], pcs: { mercy: { unlocked: false, topics: { slow, displays: switches.displays, sound: switches.sound } } } }, wait: 800 },
  { name: 'overview-loading', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { topics: nothing, acts: { 'settings.list': () => new Promise(() => {}) } } } }, wait: 800 },
  {
    name: 'overview-offline', set: at('mercy'), wait: 1800,
    do: async ({ page, pcs }) => { await page.waitForTimeout(900); pcs.mercy.online = false; pcs.mercy.drop(); },
  },
  { name: 'cpu', set: at('girni', 'cpu'), wait: 2200 },
  { name: 'memory', set: at('mercy', 'memory'), wait: 2200 },
  { name: 'gpu', set: at('girni', 'gpu') },
  { name: 'gpu-none', set: { door: 'tg', path: ['mercy', 'overview', 'gpu'], pcs: { mercy: { topics: quiet } } } },
  { name: 'disks', set: at('mercy', 'disks') },
  { name: 'cpu-loading', set: { door: 'tg', path: ['mercy', 'overview', 'cpu'], pcs: { mercy: { topics: { live: undefined, procs: undefined } } } } },
  // The PC was away before this page was opened: there is nothing old to show.
  { name: 'cpu-silent', set: { door: 'tg', path: ['mercy', 'overview', 'cpu'], pcs: { mercy: { online: false } } }, wait: 1800 },
  { name: 'cpu-error', set: { door: 'tg', path: ['mercy', 'overview', 'cpu'], pcs: { mercy: { topics: { live: undefined, procs } } } }, do: fails },
  { name: 'memory-error', set: { door: 'tg', path: ['mercy', 'overview', 'memory'], pcs: { mercy: { topics: { live: undefined, procs } } } }, do: fails },
  { name: 'gpu-error', set: { door: 'tg', path: ['mercy', 'overview', 'gpu'], pcs: { mercy: { topics: { live: undefined } } } }, do: fails },
  { name: 'disks-error', set: { door: 'tg', path: ['mercy', 'overview', 'disks'], pcs: { mercy: { topics: { live: undefined, slow: undefined } } } }, do: failing('slow') },
  { name: 'cpu-stale', set: { door: 'tg', path: ['mercy', 'overview', 'cpu'], pcs: { mercy: { topics: once(data(16, [])), acts: { 'settings.list': settings } } } }, wait: 900, do: fails },
];

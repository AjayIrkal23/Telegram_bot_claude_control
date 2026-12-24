// Overview and its pages of one figure, in every state, with the longest texts that can come (ui-shell.md 2.1).
const GB = 1024 ** 3;
const MB = 1024 ** 2;

let beat = 0;
const wobble = () => 0.6 + 0.4 * Math.sin((beat += 1) / 4) ** 2;

const gpu = (name, util, mine) => ({
  name, util, mem_used: 9.4 * GB, mem_total: 24 * GB, temp_c: 71, watts: 182, fan_pct: 55,
  ...(mine ? { procs: [{ pid: 4233, name: 'gnome-shell', mem: 158 * MB }, { pid: 9120, name: 'python3-with-a-very-long-name-that-goes-on', mem: 12 * GB }] } : {}),
});
const live = (cores, gpus) => () => ({
  cpu: { pct: Math.round(63 * wobble()), cores: Array.from({ length: cores }, (_, i) => (i * 37) % 101), mhz: 5299, load: [15.36, 14.96, 14.89], temp_c: 94 },
  mem: { total: 125.5 * GB, used: 101.2 * GB, swap_total: 19 * GB, swap_used: 8.2 * GB, pressure: 12.34 },
  gpu: gpus, disk: { read_bps: 512 * MB, write_bps: 133 * MB }, net: { rx_bps: 112 * MB * wobble(), tx_bps: 98 * MB * wobble() }, uptime_s: 2_000_000,
});
const slow = {
  disks: [
    { mount: '/', fs: 'ext4', total: 465 * GB, used: 431 * GB, avail: 10 * GB },
    { mount: '/media/ajay/Backup of the whole server from the old building 2025', fs: 'fuseblk', total: 3726 * GB, used: 1200 * GB, avail: 2526 * GB },
  ],
  temps: [{ label: 'CPU Tctl', c: 94.2 }, { label: 'NVMe Composite', c: 43.9 }, { label: 'mt7921_phy0', c: 54 }],
  fans: [{ label: 'FRNT_FAN1', rpm: 12000 }, { label: 'Graphics card fan', pct: 55 }],
  smart: [{ dev: 'nvme0', used_pct: 87, spare_pct: 9, media_errors: 12, warning: true }], power_w: 1510, claude_sessions: 12,
};
const identity = { os: 'Ubuntu 26.04', kernel: '7.0.0', cpu: 'AMD Ryzen 7 7700X 8-Core Processor', threads: 16, ram_total: 30 * GB, gpus: [], boot_at: 1_790_000_000, reboot_required: ['libc6', 'dbus'] };
const updates = { apt: Array.from({ length: 171 }, (_, i) => ({ name: `package-${i}`, from: '1.0', to: '1.1', security: i < 2 })), snap: [], firmware: [], reboot_required: [], auto: true, listed_at: 1_790_000_000 };
const procs = {
  total: 1189,
  rows: [
    { pid: 2867545, start: 1, name: 'DOCKET-Flask_Application-5001', user: 'docketrun', cpu: 191, rss: 13.5 * GB, ppid: 1, nice: 0, unit: '', own: true },
    { pid: 2855551, start: 2, name: 'chrome', user: 'mercy', cpu: 8, rss: 1.2 * GB, ppid: 1, nice: 0, unit: 'app-gnome-chrome-4471.scope', own: true },
  ],
};
const jobs = { rows: [{ id: 'j1', title: 'Upgrade all packages of this computer', kind: 'pkg.apt.upgrade', state: 'running', progress: 0.43, line: 'Unpacking libgnome-desktop-4-2 (44.5-1) over (44.4-1)', started: 1_790_000_000, root: true }] };

const settings = [{ id: 'power.mode', label: 'Power mode', kind: 'choice', value: 'power-saver', options: [{ v: 'power-saver', label: 'Power saver' }], act: { id: 'power.profile', arg: 'name' } }];
const data = (cores, gpus) => ({
  live: live(cores, gpus), slow, identity, updates, procs, services: { rows: [], failed: 3 }, jobs, guard: { state: 'locked' },
});
const both = () => ({
  mercy: { topics: data(16, [gpu('NVIDIA GeForce RTX 3050', 3, true), gpu('AMD Radeon graphics', 12, false)]), acts: { 'settings.list': settings } },
  girni: { topics: data(64, [gpu('NVIDIA RTX A5000', 98, true), gpu('NVIDIA A2', 7, true), gpu('NVIDIA A2', 0, false)]), acts: { 'settings.list': settings } },
});
const at = (pc, ...rest) => ({ door: 'tg', path: [pc, 'overview', ...rest], pcs: both() });
const quiet = { live: live(16, []), slow: { ...slow, disks: [], temps: [], fans: [], smart: [], power_w: undefined, claude_sessions: 0 }, identity: { ...identity, reboot_required: [] }, updates: { ...updates, apt: [] }, procs: { total: 0, rows: [] }, services: { rows: [], failed: 0 }, jobs: { rows: [] } };
const error = { code: 'failed', msg: 'Something went wrong on mercy. The log of vpc-agent says what.' };

export const scenes = [
  { name: 'overview', set: at('mercy'), wait: 1500 },
  { name: 'overview-girni', set: at('girni'), wait: 1500 },
  { name: 'overview-quiet', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { topics: quiet, caps: { claude: false } } } }, wait: 1200 },
  { name: 'overview-locked', set: { path: ['mercy', 'overview'], pcs: { mercy: { unlocked: false } } }, wait: 800 },
  { name: 'overview-loading', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { topics: { live: undefined, slow: undefined, identity: undefined, updates: undefined, procs: undefined } } } }, wait: 800 },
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
  {
    name: 'cpu-error', set: { door: 'tg', path: ['mercy', 'overview', 'cpu'], pcs: { mercy: { topics: { live: undefined, procs: undefined } } } },
    do: async ({ page, pcs }) => {
      await page.waitForTimeout(600);
      const sub = pcs.mercy.heard.find((message) => message.t === 'sub' && message.topic === 'live');
      pcs.mercy.send({ t: 'res', id: sub.id, ok: false, ...error });
    },
  },
];

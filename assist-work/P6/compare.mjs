// The app with the figures of the design, to be laid beside pages/w-*.html.
import { readFileSync } from 'node:fs';

const D = '/home/mercy/.claude/runs/20261223-virtual-pc/design2/assets/';
const GB = 1024 ** 3; const MB = 1024 ** 2;
const now = () => Math.round(Date.now() / 1000);
const live = (cpu, mem, total, gpu, temp, net) => () => ({
  cpu: { pct: cpu, cores: [cpu], mhz: 4000, load: [1, 1, 1], temp_c: temp }, mem: { total: total * GB, used: total * GB * mem / 100, swap_total: 0, swap_used: 0, pressure: 0 },
  gpu: [{ name: 'RTX', util: gpu, mem_used: 0, mem_total: GB, temp_c: 50 }], disk: { read_bps: 0, write_bps: 0 }, net: { rx_bps: net * MB, tx_bps: 0 }, uptime_s: 86_000,
});
const slow = (mount, total, used) => ({ disks: [{ mount, fs: 'ext4', total: total * GB, used: used * GB }], temps: [], fans: [], smart: [], claude_sessions: 0 });
const updates = (n, security) => ({ apt: Array.from({ length: n }, (_, i) => ({ name: `p${i}`, from: '1', to: '2', security: i < security })), snap: [], firmware: [], reboot_required: [], auto: false, listed_at: now() });
const term = (id, title, folder, command, min, root = false) => ({ id, title, folder, command, root, created: now() - min * 60, dead: false, status: null, viewers: 0 });
const log = (rows) => ({ more: true, rows: rows.map(([ev, act, min], i) => ({ seq: 100 - i, ts: now() - min * 60, device: 'a1', label: 'Ajay\'s phone', ev, detail: act ? { act, args: {} } : {} })) });

export const mercy = {
  topics: { live: live(12, 47, 30, 3, 41, 2.1), slow: slow('/', 900, 200), updates: updates(147, 18), claude: { rows: [] },
    terms: { rows: [term('t1', 'claude', '/home/mercy/assist', 'claude', 4), term('t2', 'build', '/home/mercy/assist/web', 'zsh', 5), term('t3', 'journalctl', '/var/log', 'bash', 6, true)] } },
  acts: { 'vpc.audit': log([['act', 'term.new', 12], ['screen_open', '', 21], ['act', 'net.wifi.connect', 45], ['act', 'svc.system', 90], ['lock', '', 240]]),
    'power.impact': { running: [{ name: 'Terminal “claude”', why: 'stops' }, { name: 'Terminal “build”', why: 'stops' }], users: [] } },
};
export const girni = {
  topics: { live: live(34, 57, 125, 62, 58, 11.4), slow: slow('/', 460, 451), updates: updates(0, 0), claude: { rows: [] },
    terms: { rows: [term('t4', 'export', '/home/docketrun/NVR-Exports', 'rsync', 38), term('t5', 'ollama logs', '/home/docketrun', 'journalctl', 180)] },
    devices: { browser_door: true, rows: [{ id: 'x', label: 'p', door: 'tg', phone: true, origin: 'https://pc-girni.docketrun.in', browser: null, last_used: 1, this: true }] } },
  acts: { 'vpc.audit': log([['act', 'files.upload', 33], ['act', 'svc.user', 200]]),
    'power.impact': { running: [{ name: 'ollama', why: 'stops' }, { name: 'pm2-docketrun', why: 'counting and uploads stop' }], users: [] } },
};
const picture = (file) => `data:image/webp;base64,${readFileSync(D + file).toString('base64')}`;
export async function pictures(page) {
  await page.evaluate(async (pics) => {
    for (const [pc, src] of Object.entries(pics)) {
      const image = new Image(); image.src = src; await image.decode();
      const canvas = Object.assign(document.createElement('canvas'), { width: image.naturalWidth, height: image.naturalHeight });
      canvas.getContext('2d').drawImage(image, 0, 0);
      await window.keepPicture(pc, canvas);
    }
  }, { mercy: picture('desk-samsung.webp'), girni: picture('desk-office.webp') });
}
const button = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first();
const change = { id: 'c1', kind: 'rev', what: 'Home 5G', net: true, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root' };
const both = { pcs: { mercy, girni } };
const SIZES = [{ width: 390, height: 844, touch: true }, { width: 360, height: 640, touch: true }, { width: 768, height: 1024, touch: true }, { width: 768, height: 1024 }, { width: 1440, height: 900 }];
const every = (name, set, then, sizes = [0, 4]) => sizes.map((i) => ({
  name: `${name}${i === 3 ? '-mouse' : ''}`, set: { ...both, ...set, size: SIZES[i] }, wait: 500,
  do: async (stage) => { await stage.page.waitForTimeout(500); await pictures(stage.page); await then?.(stage); },
}));
export const scenes = [
  ...every('home', {}, undefined, [0, 1, 2, 3, 4]),
  ...every('restart', {}, async ({ page }) => { await button(page, 'More for girni').click(); await button(page, 'Restart').click(); await button(page, /^Hold/).waitFor(); }),
  ...every('unlock', { path: ['mercy', 'settings', 'paired'], pcs: { mercy: { ...mercy, unlocked: false }, girni } }, async ({ page }) => { for (const d of '2468') await button(page, d).click(); }),
  ...every('keep', { path: ['mercy', 'settings'] }, async ({ page, pcs }) => { pcs.mercy.change(change); await button(page, /^Keep on/).waitFor(); }),
  ...every('settings', { path: ['mercy', 'settings'] }, undefined, [0, 1, 3, 4]),
  ...every('overview', { path: ['mercy', 'overview'] }, undefined, [0, 4]),
  ...every('off', { path: ['girni', 'overview'], pcs: { mercy, girni: { ...girni, online: false } } }, undefined, [0]),
  ...every('page', { path: ['mercy', 'settings', 'paired'] }, undefined, [0, 4]),
  ...every('search', {}, async ({ page }) => { await button(page, 'Search').click(); await page.getByRole('searchbox').fill('re'); await page.waitForTimeout(300); }),
  ...every('connect', { pcs: { mercy: { paired: false }, girni: { paired: false } } }),
];

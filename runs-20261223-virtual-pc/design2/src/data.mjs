// The content of all three directions: the same words and figures, so that he compares designs and not texts.
// The figures are examples in the ranges measured on the two PCs, not a live reading.
export const PCS = {
  mercy: {
    id: 'mercy', letter: 'M', place: 'Home desktop', system: 'Ubuntu 26.04', link: '38 ms', open: '27 min',
    cpu: 12, mem: 14, memOf: 30, down: '2.1', up: '0.3', disk: 61, diskText: '61 % of 1.8 TB', gpu: 3, temp: 41,
    monitors: ['Samsung', 'TCL', 'LG'], screenText: '3 monitors', needs: '147 updates, 18 for security', needsShort: '147 updates', alert: false,
  },
  girni: {
    id: 'girni', letter: 'G', place: 'Office server, shared', system: 'Ubuntu 22.04', link: '44 ms', open: '27 min',
    cpu: 34, mem: 71, memOf: 125, down: '11.4', up: '6.2', disk: 98, diskText: '9 of 466 GB free', gpu: 62, temp: 58,
    monitors: ['Office'], screenText: '1 monitor', needs: 'Disk /data nearly full, 9 GB free', needsShort: '9 GB left', alert: true,
  },
};

export const RUNNING = [
  { pc: 'mercy', icon: 'terminal-2', name: 'claude', path: '~/assist', state: 'working', since: '4 min' },
  { pc: 'mercy', icon: 'terminal-2', name: 'build', path: '~/assist/web', state: 'idle', since: '12 min' },
  { pc: 'mercy', icon: 'terminal-2', name: 'journalctl', path: '/var/log', state: 'idle', since: '2 h', root: true },
  { pc: 'girni', icon: 'terminal-2', name: 'export', path: '~/NVR-Exports', state: 'working', since: '38 min' },
  { pc: 'girni', icon: 'terminal-2', name: 'ollama logs', path: '~', state: 'working', since: '3 h' },
];

export const LATELY = [
  { pc: 'mercy', icon: 'terminal-2', what: 'Terminal “build” opened', by: 'Phone', at: '14:20' },
  { pc: 'girni', icon: 'device-desktop', what: 'Screen viewed for 6 min', by: 'Phone', at: '14:11' },
  { pc: 'mercy', icon: 'wifi', what: 'Wi-Fi changed to Home 5G, kept', by: 'Phone', at: '13:47' },
  { pc: 'girni', icon: 'refresh', what: 'Service ollama restarted', by: 'Phone', at: '12:58' },
  { pc: 'girni', icon: 'download', what: 'gate5-counts.csv downloaded', by: 'Chrome', at: '11:21' },
  { pc: 'mercy', icon: 'upload', what: '4 files uploaded to Downloads', by: 'Chrome', at: '11:05' },
  { pc: 'mercy', icon: 'lock', what: 'Locked by itself', by: '', at: '10:32' },
  { pc: 'girni', icon: 'player-play', what: 'pm2-docketrun started', by: 'Chrome', at: '10:16' },
];

export const FILES = [
  { icon: 'folder', name: 'Cam_1', size: '14 files', at: 'Today 09:12' },
  { icon: 'folder', name: 'Cam_2', size: '14 files', at: 'Today 09:12' },
  { icon: 'movie', name: '9AM - 10AM.mp4', size: '1.4 GB', at: 'Today 10:01' },
  { icon: 'movie', name: '10AM - 11AM.mp4', size: '1.5 GB', at: 'Today 11:01' },
  { icon: 'movie', name: '11AM - 12PM.mp4', size: '1.3 GB', at: 'Today 12:02' },
  { icon: 'table', name: 'gate5-counts.csv', size: '212 KB', at: 'Today 12:40' },
  { icon: 'file-type-pdf', name: 'camera positions and the angles of gate 5, final.pdf', size: '2.1 MB', at: 'Yesterday 18:22' },
  { icon: 'photo', name: 'gate5-overview.jpg', size: '3.8 MB', at: '19 Dec 16:05' },
  { icon: 'file-code', name: 'count_rules.py', size: '9 KB', at: '17 Dec 11:30' },
  { icon: 'file-zip', name: 'november.zip', size: '18.2 GB', at: '1 Dec 08:14' },
  { icon: 'file-text', name: 'handover-notes.txt', size: '4 KB', at: '28 Nov 17:55' },
  { icon: 'file-zip', name: 'october.zip', size: '17.6 GB', at: '1 Nov 08:10' },
  { icon: 'photo', name: 'gate5-map.png', size: '1.1 MB', at: '14 Oct 10:20' },
  { icon: 'file-zip', name: 'september.zip', size: '16.9 GB', at: '1 Oct 08:09' },
  { icon: 'file-zip', name: 'august.zip', size: '17.1 GB', at: '1 Sep 08:11' },
  { icon: 'file-text', name: 'camera-serials.txt', size: '2 KB', at: '12 Aug 15:44' },
];

export const HOME_FILES = [
  { icon: 'folder', name: 'assist', size: '31 items', at: 'Today 14:28' },
  { icon: 'folder', name: 'face_detect', size: '22 items', at: 'Yesterday 21:40' },
  { icon: 'folder', name: 'training', size: '18 items', at: 'Today 13:55' },
  { icon: 'file-type-pdf', name: 'site-plan-v3.pdf', size: '48 MB', at: 'Today 13:12', on: true },
  { icon: 'table', name: 'gate5-counts-dec.xlsx', size: '2 MB', at: 'Today 13:10', on: true },
  { icon: 'movie', name: 'training-clip-014.mp4', size: '1.2 GB', at: 'Today 12:58', on: true },
  { icon: 'movie', name: 'training-clip-015.mp4', size: '980 MB', at: 'Today 12:58', on: true },
  { icon: 'file-text', name: 'notes.md', size: '6 KB', at: '20 Dec 19:03' },
  { icon: 'file-zip', name: 'logos.zip', size: '14 MB', at: '18 Dec 10:47' },
  { icon: 'photo', name: 'gate5-map.png', size: '1.1 MB', at: '14 Dec 10:20' },
  { icon: 'file-code', name: 'export_clips.py', size: '5 KB', at: '12 Dec 16:31' },
  { icon: 'file-type-pdf', name: 'invoice-november.pdf', size: '320 KB', at: '2 Dec 09:15' },
  { icon: 'file-text', name: 'todo.txt', size: '1 KB', at: '30 Nov 21:02' },
];

export const PLACES = [
  { icon: 'home', name: 'Home' }, { icon: 'video', name: 'NVR-Exports', on: true }, { icon: 'download', name: 'Downloads' },
  { icon: 'database', name: 'Drives' }, { icon: 'trash', name: 'Trash' }, { icon: 'shield', name: 'As root' },
];

export const TRANSFER = {
  title: '2 of 4 files are on girni', percent: 36, speed: '6.2 MB/s', left: '4 min left',
  files: [
    { name: 'site-plan-v3.pdf', size: '48 MB', state: 'done' },
    { name: 'gate5-counts-dec.xlsx', size: '2 MB', state: 'done' },
    { name: 'training-clip-014.mp4', size: '744 MB of 1.2 GB', state: 'runs', percent: 62 },
    { name: 'training-clip-015.mp4', size: '980 MB', state: 'waits' },
  ],
};

export const SPLIT_TS = `import { prefs } from '../state/prefs';
import type { PcId } from '../types/pc';

const SNAPS = [0.25, 0.5, 0.75];
const SNAP_PX = 12;
const MIN = 0.15;
const MAX = 0.8;

/** Share of the height that the mouse area gets,
 *  kept for each PC, upright and sideways apart. */
export function place(pc: PcId, upright: boolean): number {
  const key = \`split.\${pc}.\${upright ? 'v' : 'h'}\`;
  const kept = prefs.get<number>(key);
  return clamp(kept ?? (upright ? 0.5 : 0.3));
}

export function drag(y: number, box: DOMRect): number {
  const share = 1 - (y - box.top) / box.height;
  const near = SNAPS.find(
    (snap) => Math.abs(snap - share) * box.height < SNAP_PX,
  );
  return clamp(near ?? share);
}

export function keep(pc: PcId, upright: boolean, share: number) {
  prefs.set(\`split.\${pc}.\${upright ? 'v' : 'h'}\`, share);
}

/** Below the smallest share the area closes. */
function clamp(share: number): number {
  if (share < MIN) return 0;
  return Math.min(MAX, share);
}`;

export const RULES_PY = `"""Which way across the line counts, for each camera."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    camera: str
    start: tuple[int, int]
    end: tuple[int, int]
    inward: str = "left"


GATE_5 = [
    Line("Cam_1", (212, 640), (1080, 612)),
    Line("Cam_2", (96, 540), (904, 588), inward="right"),
]


def side(line: Line, x: int, y: int) -> int:
    (ax, ay), (bx, by) = line.start, line.end
    turn = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
    return (turn > 0) - (turn < 0)`;

// A steady wave for the small charts: always the same picture for the same seed.
export function wave(seed, count, base, swing) {
  const out = [];
  let drift = 0;
  let state = seed * 9301 + 49297;
  for (let i = 0; i < count; i += 1) {
    state = (state * 9301 + 49297) % 233280;
    const noise = state / 233280 - 0.5;
    drift = drift * 0.72 + noise * swing;
    const spike = Math.exp(-(((i / count - 0.3 - (seed % 5) * 0.11) * 16) ** 2)) * swing * 1.3;
    out.push(Math.max(2, Math.min(98, base + drift + spike)));
  }
  return out;
}

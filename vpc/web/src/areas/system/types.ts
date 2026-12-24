/** What the topics of the system area send (contracts 10.4); the overview reads the same. */
export type Gpu = {
  name: string; util: number | null; mem_used: number | null; mem_total: number | null; temp_c: number | null; watts: number | null;
  fan_pct: number | null; procs?: { pid: number; name: string; mem: number | null }[];
};
export type Live = {
  cpu: { pct: number; cores: number[]; mhz: number | null; load: number[]; temp_c: number | null };
  mem: { total: number; used: number; swap_total: number; swap_used: number; pressure: number | null };
  gpu: Gpu[]; disk: { read_bps: number; write_bps: number }; net: { rx_bps: number; tx_bps: number }; uptime_s: number;
};
export type Disk = { mount: string; fs: string; total: number; used: number; avail?: number };
export type Slow = {
  disks: Disk[]; temps: { label: string; c: number }[]; fans: { label: string; rpm?: number; pct?: number }[];
  smart: { dev: string; used_pct: number; spare_pct: number; media_errors: number; warning: boolean }[];
  power_w?: number; claude_sessions: number;
};
export type Identity = { os: string; kernel: string; cpu: string; threads: number; ram_total: number; gpus: string[]; boot_at: number; reboot_required: string[] };

export type ProcRow = {
  pid: number; ppid: number; start: number; name: string; user: string; cpu: number; rss: number; nice: number; unit: string; own: boolean;
  cmd?: string; protect?: [string, string]; container?: { id: string; name: string }; service?: { unit: string; user: boolean };
};
export type Procs = { total: number; rows: ProcRow[] };

/** `protect` says, by operation, whether only the protected action may do it (`danger`) or nothing may (`refuse`). */
export type Protect = Partial<Record<string, [string, string]>>;
export type ServiceRow = { unit: string; desc: string; active: string; sub: string; enabled: string; mem: number | null; protect?: Protect };
export type Services = { rows: ServiceRow[]; failed: number };
export type TimerRow = { timer: string; unit: string; active: string; enabled: string; next: number | null; last: number | null };
export type Pm2Row = { id: number; name: string; status: string; restarts: number; cpu: number | null; mem: number | null };

export type ContainerRow = {
  id: string; name: string; image: string; state: string; status: string; project: string; cpu: number | null; mem: number | null;
  ports: string[]; protect?: [string, string];
};
export type LogRow = { t: number | null; stream: 'out' | 'err'; line: string };
export type JournalRow = { t: number; prio: number; unit: string; msg: string };
export type Batch<T> = { rows: T[]; skipped: number; cursor?: string | null };

export type AptRow = { name: string; from: string | null; to: string; security: boolean };
export type Updates = {
  apt: AptRow[]; snap: { name: string; version: string }[]; firmware: { device: string; name: string; from: string; to: string }[];
  reboot_required: string[]; auto: boolean; listed_at: number;
};
export type Simulation = { install: string[]; remove: string[]; upgrade: string[]; refused?: string };

export type SessionRow = { id: string; user: string; type: string; state: string; remote: boolean; locked: boolean; idle_s: number | null };
export type UserRow = { name: string; uid: number; full: string; admin: boolean; shell: string; me?: boolean };

/** A change with a time to run, as the core keeps it (a planned restart: `kind` `count`). */
export type Planned = { id: string; kind: string; what: string; endsAt: number; undo_act?: string };

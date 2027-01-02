import type { AuditRow } from './devices.ts';
import type { PcName } from './pc.ts';

/** What Home reads of the topics of a PC (contracts 10.4): only the fields that it shows. */
export type Live = {
  cpu: { pct: number; temp_c: number | null }; mem: { total: number; used: number }; gpu: { name: string; util: number | null; temp_c: number | null }[];
  net: { rx_bps: number; tx_bps: number };
};
export type Slow = {
  disks: { mount: string; total: number; used: number; avail?: number }[]; temps: { label: string; c: number }[];
  /** The processor in per cent, a value for 6 s, newest last: what happened before this page was open. */
  course?: number[];
};
export type Updates = { apt: { security: boolean }[]; snap: unknown[]; firmware: unknown[] };
export type Term = { id: string; title: string; root: boolean; folder: string; command: string; created: number; dead: boolean };
export type ClaudeSession = { key: string; label: string; folder: string; dead: boolean };

/** Something that waits for him. `warn`: before it costs something. */
export type Need = { pc: PcName; text: string; note: string; warn?: boolean; path: string[] };
export type OpenTerminal = { pc: PcName; id: string; title: string; root: boolean; folder: string; says: string };

/** All that Home knows of one PC. Old figures stay, with the time from which they are. */
export type Facts = {
  live: Live | null; stale: boolean; at: number | null;
  /** Bytes that are free where the system lies. */
  free: number | null;
  needs: Need[]; terminals: OpenTerminal[]; log: AuditRow[];
};

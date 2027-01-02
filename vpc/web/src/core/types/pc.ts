import type { ActionMeta } from './registry.ts';
import type { System } from './system.ts';
import type { LiveChange } from './wire.ts';

export type PcName = string;

/** One PC of `config.json` (contracts 2). */
export type Pc = {
  name: PcName; host: string; system?: System; shared: boolean; letter: string; shape: 'circle' | 'square'; place: string;
};

/** What is new in one version, as `vpc/changes.json` says it. */
export type News = { build: string; what: string[] };

/** `home`: on a shared PC that belongs with a PC of his alone, that one's address: the password is typed there. */
export type Config = { pc: PcName; build: string; bot: string; caa: boolean; pcs: Pc[]; changes?: News[]; home?: string | null };

/**
 * - `connecting`, `offline`: no answer yet, none any more.
 * - `unpaired`: this PC does not let the device in; the page shows what to do.
 * - `locked`: connected, but the PC shows nothing before the unlock (a browser).
 * - `ready`: the PC answers. In Telegram that holds without an unlock too, for everything that only looks; `unlocked` says
 *   whether more is allowed.
 */
export type Session = {
  state: 'connecting' | 'offline' | 'unpaired' | 'locked' | 'ready';
  unlocked: boolean;
  caps: Record<string, boolean | string | string[]>;
  switches: Record<string, unknown>;
  actions: Map<string, ActionMeta>;
  /** Changes with a way back that are under way there (contracts 11); `endsAt` is in the clock of this device. */
  changes: LiveChange[];
  /** Only while `offline`: the page and this PC speak different versions of the protocol, and which of the two is behind. */
  outdated?: 'app' | 'pc';
};

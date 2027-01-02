import type { Bytes } from '../lib/bytes.ts';
import type { ActionMeta } from './registry.ts';
import type { System } from './system.ts';

/** What goes over `/ws/rpc` (contracts 5) and what the page keeps for it. */
export type DeviceKey = { priv: CryptoKey; pub: Bytes };

/** One PC that knows this device. `root_pub` is pinned when it is paired and never taken from a later message. */
export type Pairing = { key: DeviceKey; device: string; rootPub: Bytes; own: boolean };

export type Platform = 'android' | 'ios' | 'tdesktop' | 'weba' | 'webk' | 'browser';
export type Method = 'pin' | 'bio' | 'passkey';

export type PasskeyAnswer = { id: string; client_data: string; auth_data: string; signature: string };

/** What a seal carries. The PIN is bytes, which `seal` wipes. */
export type Proof = { pin?: Bytes; new_pin?: Bytes; bio?: string; passkey?: PasskeyAnswer; secret?: object };
export type Seal = { epk: string; iv: string; ct: string };
export type Reply = { iv: string; ct: string };
export type Sealed = { seal: Seal; open: (reply: Reply) => Promise<Record<string, unknown>> };

export type Hello = { t: 'hello'; v: number; pc: string; host: string; nonce: string; login?: boolean; root_pub?: string };
/** A pass of the login PC: with it this browser may look at the PC that it was made for (contracts 25.3). */
export type PassGrant = { pass: string; root_pub: string; until: number };
export type Ready = {
  t: 'ready'; sid: string;
  device: { id: string; label: string; door: 'tg' | 'web'; phone: boolean; control: boolean; own?: boolean };
  unlocked_until: number | null; methods: Method[]; pin_set: boolean; root_pub: string;
  look_until?: number | null; first?: 'phone' | 'pin' | null; temp?: boolean; epoch: string;
  pc: { name: string; host: string; os: string; system?: System; shared: boolean; caa: boolean };
  /** The ids of `registry.PAGES` that this PC serves; missing: all. */
  pages?: string[];
  caps: Record<string, boolean | string | string[]>;
  switches: Record<string, unknown>;
  registry: ActionMeta[];
  prefs: Record<string, unknown>;
  build: string;
};
export type Message = { t: string; id?: number } & Record<string, any>;

export type Unlocked = { unlocked_until: number | null; reply?: Reply; need?: 'pin'; epoch?: string };
export type PasskeyOptions = {
  challenge: string; rp_id: string; user_id: string; user_name: string; exclude: string[]; allow: string[];
};

export type ChangeKind = 'rev' | 'timed' | 'count';
export type Change = {
  id: string; kind: ChangeKind; what: string; net: boolean; seconds_left: number;
  state: 'applying' | 'pending' | 'kept' | 'reverted' | 'failed' | 'cancelled';
  msg?: string; keep_act?: string; undo_act?: string;
};
/** A change with the moment, on this device's clock, at which its time is over. */
export type LiveChange = Change & { endsAt: number };

export type Job = {
  id: string; title: string; kind: string; state: 'running' | 'done' | 'failed' | 'cancelled';
  progress: number | null; line: string; rows?: unknown[]; started: number; root: boolean;
};

export type Ask = {
  id: string; kind: 'pin' | 'passkey' | 'confirm' | 'authorize' | 'show' | 'done'; device: string; name: string; value?: string;
};

/** Who asks to be let in by a number (contracts 5.3); `window`: the 8 digits from his phone, when too many ask. */
export type NumberWho = { browser: string; os: string; own: boolean; window?: string };

/** A browser that waits for its number to be typed on the phone (contracts 5.3). */
export type NumberAsk = {
  number: string; until: number; own: boolean; state: 'waiting' | 'refused' | 'expired';
};

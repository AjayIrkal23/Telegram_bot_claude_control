import type { Bytes } from '../lib/bytes.ts';
import type { VpcError } from '../net/error.ts';
import type { Pc, Session } from './pc.ts';
import type { Ask, Change, Job, LiveChange, Method, NumberAsk, PasskeyOptions, Proof, Ready, Unlocked } from './wire.ts';

export type LinkState = Session & {
  /** Why the PC refuses this device, in its own words. */
  refusal: { code: string; msg: string } | null;
  ready: Ready | null;
  methods: Method[];
  pinSet: boolean;
  /** Seconds, this device's clock; null while locked or when the PC names no end. */
  unlockedUntil: number | null;
  /** Milliseconds of the last round trip. */
  rtt: number | null;
  /** When the PC was heard last (ms), also from before a reload; null: never. */
  lastSeen: number | null;
  offlineSince: number | null;
  changes: LiveChange[];
  jobs: Job[];
  ask: Ask | null;
  number: NumberAsk | null;
  /** Let in "only for today": nothing is offered that would stay on this device (installing, notifications). */
  guest?: boolean;
};

export type TopicState<T = unknown> = { data: T | null; error: VpcError | null; stale: boolean; at: number | null };
export type TopicHandle = { get: () => TopicState; subscribe: (listener: () => void) => () => void };

/** What a PC tells once, without being asked. */
export type LinkEvent =
  | { type: 'toast'; kind: 'info' | 'warn'; text: string }
  | { type: 'change'; change: Change }       // it is over: kept, reverted, failed or cancelled
  | { type: 'job'; job: Job }
  | { type: 'locked'; reason: string }
  | { type: 'connected'; own: boolean };     // a browser that was let in by its number

/** One PC as the app uses it. `net/link.ts` is the real one, `testing/fakeLink.ts` the one of the area tests. */
export interface Link {
  readonly pc: Pc;
  get(): LinkState;
  subscribe(listener: () => void): () => void;
  on(listener: (event: LinkEvent) => void): () => void;
  topic(topic: string, args?: object): TopicHandle;
  request(act: string, args: object): Promise<any>;
  /** A signed action. With a proof it carries a seal; a sealed answer comes back opened. */
  root(act: string, args: object, proof?: Proof): Promise<any>;
  /** `enrol`: also prepares the message that switches the fingerprint on, from the same PIN bytes. */
  unlock(proof: Proof, enrol?: boolean): Promise<Unlocked & { bio?: string; enrol?: () => Promise<string> }>;
  /** The first PIN of a PC that has none; unlocks with it at once. The bytes are wiped. */
  setPin(pin: Bytes): Promise<Unlocked & { enrol?: () => Promise<string> }>;
  passkeyOptions(): Promise<PasskeyOptions>;
  passkeyRegister(answer: Record<string, unknown>): Promise<void>;
  pair(code: string, label: string): Promise<void>;
  /** Whether a PC that does not know this device answers at all. */
  probe(): Promise<boolean>;
  askByNumber(who: { browser: string; os: string; own: boolean }): Promise<void>;
  cancelNumber(): void;
  active(): void;
  answered(askId: string): void;
  retry(): void;
  /** Opens a new socket: only that one may keep a change of the network (contracts 11). */
  reopen(): void;
}

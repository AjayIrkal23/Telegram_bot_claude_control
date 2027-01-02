import type { Bytes } from '../lib/bytes.ts';
import type { VpcError } from '../net/error.ts';
import type { Pc, Session } from './pc.ts';
import type { Ask, Change, Job, LiveChange, Method, NumberAsk, NumberWho, PassGrant, PasskeyOptions, Proof, Ready, Unlocked } from './wire.ts';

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
  /** Seconds: until when this browser may look without the unlock, as it came in with the password; null: it did not. */
  lookUntil: number | null;
  /** False: signed in with the password and not yet confirmed (contracts 25.4). It may look, not act. */
  control: boolean;
  /** What the first control needs, while `control` is false. */
  first: 'phone' | 'pin' | null;
  /** The PC keeps the entry of this browser only for a day. */
  temp: boolean;
  /** A name and a password are set on this PC: its greeting said so. */
  loginOffered: boolean;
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

/** The PIN that was just right, sealed a second time so that nobody types it twice: good for one of the two, once. */
export type Again = {
  /** Switches the fingerprint on; its first token. */
  enrol: () => Promise<string>;
  /** Lets the PC know a passkey that this browser has made. */
  addPasskey: (made: Record<string, unknown>) => Promise<void>;
  /** False after another seal, after a lock, on another connection, and two minutes after the PIN: then it is asked for again. */
  fresh: () => boolean;
};

/** One PC as the app uses it. `net/link.ts` is the real one, `testing/fakeLink.ts` the one of the area tests. */
export interface Link {
  readonly pc: Pc;
  get(): LinkState;
  subscribe(listener: () => void): () => void;
  on(listener: (event: LinkEvent) => void): () => void;
  topic(topic: string, args?: object): TopicHandle;
  /** All topics on view are read anew, and the values of pages that he has left are forgotten. */
  readAnew(): void;
  request(act: string, args: object): Promise<any>;
  /** A signed action. With a proof it carries a seal; a sealed answer comes back opened. */
  root(act: string, args: object, proof?: Proof): Promise<any>;
  /** `once`: also seals the same PIN once more, for `again`. */
  unlock(proof: Proof, once?: boolean): Promise<Unlocked & { bio?: string; again?: Again }>;
  /** The first PIN of a PC that has none; unlocks with it at once. The bytes are wiped. */
  setPin(pin: Bytes): Promise<Unlocked & { again?: Again }>;
  passkeyOptions(): Promise<PasskeyOptions>;
  pair(code: string, label: string): Promise<void>;
  /** Signs this browser in with the name and the password of this PC (contracts 25.2). `window`: a code from his phone. */
  signIn(user: string, password: string, own: boolean, window?: string): Promise<void>;
  /** Asks the greeting of this PC whether a name and a password are set; says it in `loginOffered`. Nothing is sent. */
  offer(): Promise<void>;
  /** A pass of this PC for another one (contracts 25.3). `not_shown`: it gives none for that PC. */
  loginPass(host: string): Promise<PassGrant>;
  /** Whether a PC that does not know this device answers at all. */
  probe(): Promise<boolean>;
  askByNumber(who: NumberWho): Promise<void>;
  cancelNumber(): void;
  active(): void;
  answered(askId: string): void;
  /** Connects now. Ends when the PC has answered or not; which of the two stands in `get()`. */
  retry(): Promise<void>;
  /** Opens a new socket: only that one may keep a change of the network (contracts 11). */
  reopen(): void;
}

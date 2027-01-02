import { b64u, type Bytes } from '../lib/bytes.ts';
import { deviceId, random } from '../lib/crypto.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { Pc } from '../types/pc.ts';
import type { System } from '../types/system.ts';
import type { Change } from '../types/wire.ts';
import { knock, type Knocking } from './fakeDoors.ts';
import { makeRootKey, type RootKey } from './fakeKeys.ts';
import { FakeLogin, type FakeWeb, type Refusal } from './fakeLogin.ts';
import { answersOf, methodsOf, newEpoch, prefsOf, type Connected } from './fakeSession.ts';

export type { Refusal };
export type FakeOptions = {
  pc: Pc; actions: ActionMeta[]; caps?: Record<string, unknown>; switches?: Record<string, unknown>;
  /** What each topic sends: a value, a function that gives one every second, or an `Error` (VpcError) that refuses it. */
  topics?: Record<string, unknown>;
  /** The level of each topic, from the registry: a browser that only looks gets level `L` alone. Without it, all of them. */
  levels?: Record<string, string>;
  /** The answer of an action, or a function that gives it or throws `{code, msg, extra}`. */
  acts?: Record<string, unknown>;
  pin?: string | null; code?: Bytes; prefs?: Record<string, unknown>; caa?: boolean; build?: string; burst?: number;
  system?: System; pages?: string[];
  /** A name and a password set on this PC. */
  web?: FakeWeb;
};
/** `control`: false for a browser that only signed in; `look`: until when it may look without the unlock. */
export type Device = {
  pub: Bytes; label: string; phone: boolean; until: number | null; bio: string | null; passkey: boolean;
  control: boolean; look: number | null; temp: boolean;
};
export type Client = { receive: (text: string) => Promise<void>; send: (message: object) => void; close: (code?: number) => void; ended: () => void; locked: () => void };
/** A browser whose number he has not typed yet; `tell` reaches the socket on which it waits now. */
export type Waiting = {
  req: string; pub: Bytes; number: string; resumed: number; approved: boolean; tell: (message: object) => void; answer: (approved: boolean) => Promise<void>;
};

/** A PC that keeps to contracts 5 to 7 with real cryptography, without a network: for the tests of the core and for its pictures. */
export class FakePc {
  readonly pc: Pc;
  options: FakeOptions;
  login: FakeLogin;
  root!: RootKey;
  online = true;
  pin: string | null;
  tries = 5;
  devices = new Map<string, Device>();
  clients = new Set<Client>();
  changes: Change[] = [];
  /** Every message of the app after its handshake, and every action that ran, with what its seal held. */
  heard: any[] = [];
  ran: { act: string; args: any; sealed: any }[] = [];
  waiting: Waiting | null = null;
  /** Strangers have used up the asking by number: only these 8 digits from his phone get through (5.3). */
  crowded: string | null = null;
  /** The next `req` or `root` never arrives: the line breaks in front of it. */
  loses = false;
  /** What came in and changed something, by its `rid` (5.4), and for how many seconds back it remembers. */
  kept = new Map<string, { data?: unknown; error?: unknown }>();
  remembers = 600;

  constructor(options: FakeOptions) {
    this.pc = options.pc;
    this.options = options;
    this.login = new FakeLogin(options.web ?? null, options.pc.name);
    this.pin = options.pin === undefined ? '246813' : options.pin;
  }

  async start(): Promise<this> {
    this.root = await makeRootKey();
    return this;
  }

  send(message: object): void { this.clients.forEach((client) => client.send(message)); }
  drop(code = 1006): void { [...this.clients].forEach((client) => client.close(code)); }

  change(change: Change): void {
    this.changes = [...this.changes.filter(({ id }) => id !== change.id), ...(['applying', 'pending'].includes(change.state) ? [change] : [])];
    this.send({ t: 'change', change });
  }

  lock(reason = 'idle'): void {
    this.devices.forEach((device) => { device.until = null; });
    this.clients.forEach((client) => client.locked());
    this.send({ t: 'locked', reason });
  }

  /** Looking ends for every browser that signed in: a new password, "Not me", time (25.2). */
  endLooking(): void {
    this.devices.forEach((device) => { device.look = null; });
    this.send({ t: 'locked', reason: 'login' });
  }

  /** A device that is paired already. */
  async know(pub: Bytes, label = 'Ajay\'s phone', phone = true): Promise<Device> {
    const device: Device = { pub, label, phone, until: null, bio: null, passkey: false, control: true, look: null, temp: false };
    this.devices.set(await deviceId(pub), device);
    return device;
  }

  /** A browser that signed in, or came with a pass: it may look; what it could do before stays. */
  async welcome(pub: Bytes, own: boolean, look: number): Promise<string> {
    const id = await deviceId(pub);
    const known = this.devices.get(id) ?? Object.assign(await this.know(pub, 'Chrome on Windows', false), { control: false, temp: !own });
    known.look = look;
    return id;
  }

  /** One socket. `out` sends to the app, `end` closes it; the answer takes what the app sends. */
  accept(out: (text: string) => void, end: (code: number) => void, tg: boolean): Client {
    const nonce = random(32);
    const sid = b64u(random(16));
    const host = this.pc.host;
    let id = '';
    let open = true;
    let epoch = newEpoch();
    const send = (message: object) => { if (open) out(JSON.stringify(message)); };
    const at: Connected = {
      fake: this, host, sid, tg, nonce, send, device: () => this.devices.get(id)!, subs: new Map(), open: () => open,
      epoch: () => epoch, renew: () => { epoch = newEpoch(); },
    };
    const system = this.options.system ?? this.pc.system ?? 'linux';
    const ready = async (known: Device) => {
      const unlocked = (known.until ?? 0) > Date.now() / 1000;
      send({
        t: 'ready', sid, device: { id, label: known.label, door: tg ? 'tg' : 'web', phone: known.phone, control: known.control, own: !known.temp },
        unlocked_until: unlocked ? known.until : null, look_until: known.look, first: known.control ? null : this.login.web?.first ?? 'phone',
        temp: known.temp, epoch, methods: methodsOf(at), pin_set: this.pin !== null, root_pub: b64u(this.root.pub),
        pc: { name: this.pc.name, host, system, os: system === 'windows' ? 'Windows 11' : this.pc.shared ? 'Ubuntu 22.04' : 'Ubuntu 26.04', shared: this.pc.shared, caa: this.options.caa ?? true },
        ...(this.options.pages ? { pages: this.options.pages } : {}),
        caps: { desktop: true, own: !this.pc.shared, ...this.options.caps }, switches: { idle_minutes: 15, unlock_hours: 4, danger_minutes: 0, ...this.options.switches },
        registry: this.options.actions, prefs: prefsOf(at), build: this.options.build ?? '2026-12-24.1',
      });
      this.changes.forEach((change) => send({ t: 'change', change }));
    };
    const answers = answersOf(at);
    const door: Knocking = {
      fake: this, host, nonce, send, close: (code) => client.close(code),
      enter: async (known, entry, auth) => { id = known; this.heard.push(auth); await ready(entry); },
    };
    const receive = async (text: string) => {
      const m = JSON.parse(text);
      if (await knock(door, m)) return;
      if (!id) { client.close(4008); return; }
      this.heard.push(m);
      if (m.t === 'unsub') { at.subs.delete(m.id); return; }
      if ((m.t === 'req' || m.t === 'root') && this.loses) { this.loses = false; client.close(1006); return; }
      if (!answers[m.t]) return;
      try {
        send({ t: 'res', id: m.id, ok: true, data: await answers[m.t](m) });
      } catch (error) {
        const { code = 'failed', msg = String(error), extra = {} } = error as Refusal;
        send({ t: 'res', id: m.id, ok: false, code, msg, extra });
      }
    };
    const client: Client = {
      receive, send, locked: () => { epoch = newEpoch(); },
      close: (code = 1006) => { if (!open) return; open = false; this.clients.delete(client); end(code); },
      ended: () => { open = false; this.clients.delete(client); },
    };
    this.clients.add(client);
    send({ t: 'hello', v: 1, pc: this.pc.name, host, nonce: b64u(nonce), login: Boolean(this.login.web), root_pub: b64u(this.root.pub) });
    return client;
  }
}

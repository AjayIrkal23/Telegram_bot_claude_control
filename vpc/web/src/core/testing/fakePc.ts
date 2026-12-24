import { b64u, lp, unb64u, utf8, type Bytes } from '../lib/bytes.ts';
import { deviceId, hmac, random, sha256, webNumber } from '../lib/crypto.ts';
import { freePrefs } from '../net/state.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { Pc } from '../types/pc.ts';
import type { System } from '../types/system.ts';
import type { Change, Method } from '../types/wire.ts';
import { makeRootKey, unseal, verify, type RootKey } from './fakeKeys.ts';

export type FakeOptions = {
  pc: Pc; actions: ActionMeta[]; caps?: Record<string, unknown>; switches?: Record<string, unknown>; topics?: Record<string, unknown>;
  /** The answer of an action, or a function that gives it or throws `{code, msg, extra}`. */
  acts?: Record<string, unknown>;
  pin?: string | null; code?: Bytes; prefs?: Record<string, unknown>; caa?: boolean; build?: string; burst?: number;
  system?: System; pages?: string[];
};
type Device = { pub: Bytes; label: string; phone: boolean; until: number | null; bio: string | null; passkey: boolean };
export type Client = { receive: (text: string) => Promise<void>; send: (message: object) => void; close: (code?: number) => void; ended: () => void };
/** A browser whose number he has not typed yet; `tell` reaches the socket on which it waits now. */
type Waiting = { req: string; pub: Bytes; number: string; tell: (message: object) => void; answer: (approved: boolean) => Promise<void> };
export type Refusal = { code: string; msg?: string; extra?: object };

const now = () => Date.now() / 1000;
const fail = (code: string, msg = '', extra = {}): never => { throw { code, msg, extra } satisfies Refusal; };

/** A PC that keeps to contracts 5 to 7 with real cryptography, without a network: for the tests of the core and for its pictures. */
export class FakePc {
  readonly pc: Pc;
  options: FakeOptions;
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

  constructor(options: FakeOptions) {
    this.pc = options.pc;
    this.options = options;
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
    this.send({ t: 'locked', reason });
  }

  /** One socket. `out` sends to the app, `end` closes it; the answer takes what the app sends. */
  accept(out: (text: string) => void, end: (code: number) => void, tg: boolean): Client {
    const nonce = random(32);
    const sid = b64u(random(16));
    const subs = new Map<number, string>();
    const host = this.pc.host;
    let id = '';
    let seq = 0;
    let clock = 0;
    let open = true;
    const send = (message: object) => { if (open) out(JSON.stringify(message)); };
    const device = () => this.devices.get(id)!;
    const unlocked = () => (device().until ?? 0) > now();
    const prefs = () => (unlocked() ? this.options.prefs ?? {} : freePrefs(this.options.prefs ?? {}));
    const methods = (): Method[] => [...(this.pin && !device().passkey ? ['pin' as const] : []), ...(device().bio ? ['bio' as const] : []), ...(device().passkey ? ['passkey' as const] : [])];

    const open_ = async (seal: any) => {
      const opened = await unseal(this.root, sid, host, seal).catch(() => fail('failed', 'The seal does not fit.'));
      if (opened.plain.n <= clock) fail('failed', 'This seal was used before.');
      clock = opened.plain.n;
      return opened;
    };
    const prove = (plain: Record<string, any>, need: boolean) => {
      if (plain.pin !== undefined) {
        if (plain.pin !== this.pin) { this.tries -= 1; fail('wrong_pin', 'Wrong PIN', { tries_left: this.tries }); }
        this.tries = 5;
      } else if (plain.bio !== undefined) {
        if (plain.bio !== device().bio) fail('wrong_token', 'Unknown fingerprint');
      } else if (!plain.passkey && need) fail('need_pin');
    };
    /** Signed messages are looked at one after the other, in the order in which they came; what they start runs side by side (root/server.py). */
    let turn: Promise<unknown> = Promise.resolve();
    const take = async ({ body, sig }: any) => {
      if (!await verify(device().pub, sig, lp('vpc1 act', host, await sha256(utf8(body))))) fail('failed', 'The signature does not fit.');
      const { sid: of, seq: n, act, args, seal } = JSON.parse(body);
      if (of !== sid || n <= seq) fail('failed', 'This was sent before.');
      seq = n;
      const meta = this.options.actions.find((one) => one.id === act) ?? fail('unknown_action');
      return { act, args, meta, opened: seal ? await open_(seal) : null };
    };
    const run = async (act: string, args: any, sealed: any = null) => {
      this.ran.push({ act, args, sealed });
      const answer = this.options.acts?.[act];
      return typeof answer === 'function' ? answer(args, this) : answer ?? true;
    };
    const system = this.options.system ?? this.pc.system ?? 'linux';
    const ready = async (known: Device) => {
      send({
        t: 'ready', sid, device: { id, label: known.label, door: tg ? 'tg' : 'web', phone: known.phone }, unlocked_until: unlocked() ? known.until : null,
        methods: methods(), pin_set: this.pin !== null, root_pub: b64u(this.root.pub),
        pc: { name: this.pc.name, host, system, os: system === 'windows' ? 'Windows 11' : this.pc.shared ? 'Ubuntu 22.04' : 'Ubuntu 26.04', shared: this.pc.shared, caa: this.options.caa ?? true },
        ...(this.options.pages ? { pages: this.options.pages } : {}),
        caps: { desktop: true, own: !this.pc.shared, ...this.options.caps }, switches: { idle_minutes: 15, unlock_hours: 4, danger_minutes: 0, ...this.options.switches },
        registry: this.options.actions, prefs: prefs(), build: this.options.build ?? '2026-12-24.1',
      });
      this.changes.forEach((change) => send({ t: 'change', change }));
    };

    const answers: Record<string, (m: any) => Promise<any>> = {
      req: async ({ act, args }) => {
        const meta = this.options.actions.find((one) => one.id === act) ?? fail('unknown_action');
        if (meta.by === 'R' || meta.level === 'D') fail('need_signed');
        if (meta.level !== 'L' && !unlocked()) fail('locked', 'Locked');
        return run(act, args);
      },
      root: async (message) => {
        const taken = turn.then(() => take(message));
        turn = taken.catch(() => {});
        const { act, args, meta, opened } = await taken;
        if (act === 'auth.pin.set') { this.pin = opened!.plain.new_pin; return run(act, args); }
        if (meta.level !== 'L' && !unlocked()) fail('locked', 'Locked');
        if (meta.level === 'D') prove(opened?.plain ?? {}, true);
        if (act === 'auth.pin.change') this.pin = opened!.plain.new_pin;
        if (act === 'auth.lock' || act === 'vpc.lock_all') this.lock('lock_all');
        const data = await run(act, args, opened?.plain);
        return data?.sealed && opened ? { reply: await opened.reply(data.sealed) } : data;
      },
      unlock: async ({ seal }) => {
        if (!this.pin) fail('need_pin_setup', 'No PIN yet');
        const { plain, reply } = await open_(seal);
        prove(plain, true);
        device().until = now() + (plain.bio ? 4 * 3600 : 15 * 60);
        send({ t: 'prefs', prefs: prefs() });
        if (!plain.bio) return { unlocked_until: device().until };
        device().bio = b64u(random(32));
        return { unlocked_until: device().until, reply: await reply({ bio: device().bio }) };
      },
      bio_enroll: async ({ seal }) => {
        const { plain, reply } = await open_(seal);
        prove({ pin: plain.pin }, true);
        device().bio = b64u(random(32));
        return { reply: await reply({ bio: device().bio }) };
      },
      sub: async ({ id: sub, topic }) => {
        const data = this.options.topics?.[topic];
        const need = !tg || ['terms', 'devices', 'jobs', 'services', 'windows', 'apps', 'containers', 'monitors', 'users', 'pm2', 'netuse'].includes(topic);
        if (need && !unlocked()) fail('locked', 'Locked');
        subs.set(sub, topic);
        // A function gives a value a second, and a few at once, as a PC that somebody has watched for a while.
        const say = () => { if (open && subs.has(sub)) send({ t: 'ev', id: sub, data: typeof data === 'function' ? data(this) : data }); };
        const goesOn = typeof data === 'function';
        if (data !== undefined) setTimeout(() => { for (let n = 0; n < (goesOn ? this.options.burst ?? 1 : 1); n += 1) say(); }, 0);
        if (goesOn) { const timer = setInterval(() => { if (open && subs.has(sub)) say(); else clearInterval(timer); }, 1000); }
        return true;
      },
    };

    const receive = async (text: string) => {
      const m = JSON.parse(text);
      if (m.t === 'auth') {
        const known = this.devices.get(m.device);
        if (!known) { send({ t: 'refused', code: 'unknown_device', msg: `${this.pc.name} does not know this device.` }); client.close(4001); return; }
        if (!await verify(known.pub, m.sig, lp('vpc1 auth', host, nonce))) { send({ t: 'refused', code: 'bad_signature', msg: 'Bad signature' }); client.close(4001); return; }
        id = m.device;
        this.heard.push(m);
        await ready(known);
      } else if (m.t === 'pair') {
        const pub = unb64u(m.pub);
        if (!this.options.code || m.mac !== await hmac(this.options.code, lp('vpc1 pair', host, pub))) {
          send({ t: 'refused', code: 'refused', msg: 'wrong code, 2 tries left' }); client.close(4001); return;
        }
        await this.know(pub, m.label, m.platform === 'android' || m.platform === 'ios');
        send({ t: 'paired', device: await deviceId(pub), root_pub: b64u(this.root.pub), mac: await hmac(this.options.code, lp('vpc1 pair ok', host, pub, this.root.pub)) });
      } else if (m.t === 'web_begin') {
        const [pub, req, nonceP] = [unb64u(m.pub), b64u(random(16)), random(32)];
        send({ t: 'web_challenge', req, root_pub: b64u(this.root.pub), nonce_p: b64u(nonceP) });
        reveal = async (r) => {
          const nB = unb64u(r.n_b);
          if (b64u(await sha256(lp('vpc1 web commit', host, pub, nB))) !== m.commit) { client.close(4001); return; }
          const waiting: Waiting = {
            req, pub, number: await webNumber(host, pub, nB, this.root.pub, nonceP), tell: send,
            answer: async (approved) => {
              if (approved) (await this.know(pub, 'Browser', false)).until = now() + 15 * 60;
              waiting.tell({ t: 'web_result', req, approved, ...(approved ? { device: await deviceId(pub) } : {}) });
            },
          };
          this.waiting = waiting;
          send({ t: 'web_wait', req, expires: now() + 300 });
        };
      } else if (m.t === 'web_reveal') await reveal(m);
      else if (m.t === 'web_resume') {
        const { waiting } = this;
        if (!waiting || m.req !== waiting.req || !await verify(waiting.pub, m.sig, lp('vpc1 web resume', host, nonce, m.req))) { client.close(4001); return; }
        waiting.tell = send;
      }
      else if (!id) client.close(4008);
      else {
        this.heard.push(m);
        if (m.t === 'unsub') { subs.delete(m.id); return; }
        if (!answers[m.t]) return;
        try {
          send({ t: 'res', id: m.id, ok: true, data: await answers[m.t](m) });
        } catch (error) {
          const { code = 'failed', msg = String(error), extra = {} } = error as Refusal;
          send({ t: 'res', id: m.id, ok: false, code, msg, extra });
        }
      }
    };
    let reveal: (m: any) => Promise<void> = async () => {};
    const client: Client = {
      receive, send,
      close: (code = 1006) => { if (!open) return; open = false; this.clients.delete(client); end(code); },
      ended: () => { open = false; this.clients.delete(client); },
    };
    this.clients.add(client);
    send({ t: 'hello', v: 1, pc: this.pc.name, host, nonce: b64u(nonce) });
    return client;
  }

  /** A device that is paired already. */
  async know(pub: Bytes, label = 'Ajay\'s phone', phone = true): Promise<Device> {
    const device: Device = { pub, label, phone, until: null, bio: null, passkey: false };
    this.devices.set(await deviceId(pub), device);
    return device;
  }
}

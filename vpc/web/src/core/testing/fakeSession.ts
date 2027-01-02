import { b64u, lp, utf8, type Bytes } from '../lib/bytes.ts';
import { random, sha256 } from '../lib/crypto.ts';
import { freePrefs } from '../net/state.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { Method } from '../types/wire.ts';
import { unseal, verify } from './fakeKeys.ts';
import { fail, LOOK_ONLY, now } from './fakeLogin.ts';
import type { Device, FakePc } from './fakePc.ts';

/** What needs no epoch at vpc-root (6.2). */
const UNSIGNED_EPOCH = new Set(['auth.lock', 'auth.signout', 'auth.pin.set', 'vpc.lock_all', 'vpc.chat.close']);
export const newEpoch = () => b64u(random(6));
const unlockedUntil = (device: Device) => (device.until ?? 0) > now();

/** One connection after its handshake, as the answers see it. */
export type Connected = {
  fake: FakePc; host: string; sid: string; tg: boolean; nonce: Bytes;
  send: (message: object) => void;
  device: () => Device;
  epoch: () => string; renew: () => void;
  subs: Map<number, string>;
  open: () => boolean;
};

export const prefsOf = ({ fake, device }: Connected) => (unlockedUntil(device()) ? fake.options.prefs ?? {} : freePrefs(fake.options.prefs ?? {}));
export const methodsOf = ({ fake, device }: Connected): Method[] => [
  ...(fake.pin && !device().passkey ? ['pin' as const] : []), ...(device().bio ? ['bio' as const] : []), ...(device().passkey ? ['passkey' as const] : []),
];

/** What a connected device may ask (contracts 5.4, 6): signatures, seals, PINs, the epoch and what a lost answer became. */
export function answersOf(at: Connected): Record<string, (m: any) => Promise<any>> {
  const { fake, host, sid, tg, send, device, subs } = at;
  const unlocked = () => unlockedUntil(device());
  let seq = 0;
  let clock = 0;
  const may = (act: string) => { if (!device().control && !LOOK_ONLY.has(act)) fail('need_phone', 'Confirm this browser on your phone first.'); };
  const opened = async (seal: any) => {
    const found = await unseal(fake.root, sid, host, seal).catch(() => fail('failed', 'The seal does not fit.'));
    if (found.plain.n <= clock) fail('failed', 'This seal was used before.');
    clock = found.plain.n;
    return found;
  };
  const prove = (plain: Record<string, any>, need: boolean) => {
    if (plain.pin !== undefined) {
      if (plain.pin !== fake.pin) { fake.tries -= 1; fail('wrong_pin', 'Wrong PIN', { tries_left: fake.tries }); }
      fake.tries = 5;
    } else if (plain.bio !== undefined) {
      if (plain.bio !== device().bio) fail('wrong_token', 'Unknown fingerprint');
    } else if (!plain.passkey && need) fail('need_pin');
  };
  const passkeyFirst = (plain: Record<string, any>) => {
    if (plain.pin !== undefined && device().passkey) fail('refused', 'This browser unlocks with its passkey first.', { methods: methodsOf(at) });
  };
  /** Signed messages are looked at one after the other, in the order in which they came; what they start runs side by side (root/server.py). */
  let turn: Promise<unknown> = Promise.resolve();
  const take = async ({ body, sig }: any) => {
    if (!await verify(device().pub, sig, lp('vpc1 act', host, await sha256(utf8(body))))) fail('failed', 'The signature does not fit.');
    const { sid: of, seq: n, epoch: signed, act, args, seal } = JSON.parse(body);
    if (of !== sid || n <= seq) fail('failed', 'This was sent before.');
    seq = n;
    const meta = fake.options.actions.find((one) => one.id === act) ?? (act === 'passkey_register' ? { level: 'U' } as ActionMeta : fail('unknown_action'));
    may(act);
    if (!UNSIGNED_EPOCH.has(act) && !(meta.level === 'L' && tg) && signed !== at.epoch()) fail('locked', 'This was signed before the last lock.');
    return { act, args, meta, sealed: seal ? await opened(seal) : null };
  };
  const run = async (act: string, args: any, sealed: any = null) => {
    fake.ran.push({ act, args, sealed });
    const answer = fake.options.acts?.[act];
    return typeof answer === 'function' ? answer(args, fake) : answer ?? true;
  };
  /** What changes something is noted by its `rid`, so that a page whose line broke can ask (5.4). */
  const noted = async (rid: string | undefined, level: string, work: () => Promise<unknown>) => {
    if (!rid || level === 'L') return work();
    try {
      const data = await work();
      fake.kept.set(rid, { data });
      return data;
    } catch (error) {
      fake.kept.set(rid, { error });
      throw error;
    }
  };

  return {
    req: async ({ rid, act, args }) => {
      const meta = fake.options.actions.find((one) => one.id === act) ?? fail('unknown_action');
      if (meta.by === 'R' || meta.level === 'D') fail('need_signed');
      may(act);
      if (meta.level !== 'L' && !unlocked()) fail('locked', 'Locked');
      return noted(rid, meta.level, () => run(act, args));
    },
    root: async (message) => {
      const taken = turn.then(() => take(message));
      turn = taken.catch(() => {});
      const { act, args, meta, sealed } = await taken;
      if (act === 'auth.pin.set') { fake.pin = sealed!.plain.new_pin; return run(act, args); }
      if (meta.level !== 'L' && !unlocked() && !UNSIGNED_EPOCH.has(act)) fail('locked', 'Locked');
      if (meta.level === 'D' && act !== 'auth.pin.change') passkeyFirst(sealed?.plain ?? {});
      if (meta.level === 'D') prove(sealed?.plain ?? {}, true);
      if (act === 'passkey_register') prove({ pin: sealed?.plain.pin }, true);
      if (act === 'auth.pin.change') fake.pin = sealed!.plain.new_pin;
      if (act === 'auth.lock' || act === 'vpc.lock_all') fake.lock('lock_all');
      const data = await noted(message.rid, meta.level, () => run(act, args, sealed?.plain)) as any;
      return data?.sealed && sealed ? { reply: await sealed.reply(data.sealed) } : data;
    },
    answer: async ({ rid }) => {
      const done = fake.kept.get(rid) ?? fail('not_found', '', { kept_s: fake.remembers });
      if (done.error) throw done.error;
      return done.data;
    },
    unlock: async ({ seal }) => {
      if (fake.login.web?.first !== 'pin') may('unlock');
      if (!fake.pin) fail('need_pin_setup', 'No PIN yet');
      const { plain, reply } = await opened(seal);
      passkeyFirst(plain);
      prove(plain, true);
      device().control = true;      // with `web_control: pin` the PIN is that yes (25.4)
      device().until = now() + (plain.bio ? 4 * 3600 : 15 * 60);
      at.renew();
      send({ t: 'prefs', prefs: prefsOf(at) });
      const answer = { unlocked_until: device().until, epoch: at.epoch() };
      if (!plain.bio) return answer;
      device().bio = b64u(random(32));
      return { ...answer, reply: await reply({ bio: device().bio }) };
    },
    bio_enroll: async ({ seal }) => {
      may('bio_enroll');
      if (!unlocked()) fail('locked', 'Unlock first.');
      const { plain, reply } = await opened(seal);
      prove({ pin: plain.pin }, true);
      device().bio = b64u(random(32));
      return { reply: await reply({ bio: device().bio }) };
    },
    login_pass: async ({ host: other }) => {
      if (!unlocked() && !((device().look ?? 0) > now())) fail('locked', 'Sign in again.');
      return fake.login.give(device().pub, !device().temp, other);
    },
    pass: async ({ pass }) => {
      const taken = await fake.login.take(pass, b64u(device().pub), host);
      device().look = taken.until;
      return { look_until: taken.until };
    },
    sub: async ({ id: sub, topic }) => {
      const data = fake.options.topics?.[topic];
      const need = !tg || ['terms', 'devices', 'jobs', 'services', 'windows', 'apps', 'containers', 'monitors', 'users', 'pm2', 'netuse'].includes(topic);
      const looks = !tg && (device().look ?? 0) > now() && (fake.options.levels?.[topic] ?? 'L') === 'L';
      if (need && !unlocked() && !looks) fail('locked', 'Locked');
      if (data instanceof Error) throw data;      // as `renderArea`: a VpcError is the topic's answer
      subs.set(sub, topic);
      // A function gives a value a second, and a few at once, as a PC that somebody has watched for a while.
      const say = () => { if (at.open() && subs.has(sub)) send({ t: 'ev', id: sub, data: typeof data === 'function' ? data(fake) : data }); };
      const goesOn = typeof data === 'function';
      if (data !== undefined) setTimeout(() => { for (let n = 0; n < (goesOn ? fake.options.burst ?? 1 : 1); n += 1) say(); }, 0);
      if (goesOn) { const timer = setInterval(() => { if (at.open() && subs.has(sub)) say(); else clearInterval(timer); }, 1000); }
      return true;
    },
  };
}

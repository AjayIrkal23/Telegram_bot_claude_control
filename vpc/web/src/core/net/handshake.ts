import { b64u, codeBytes, lp, unb64u, type Bytes } from '../lib/bytes.ts';
import { deviceId, hmac, random, sealLogin, sha256, sign, webNumber } from '../lib/crypto.ts';
import type { Pc } from '../types/pc.ts';
import type { DeviceKey, Hello, NumberWho, Pairing, Platform, Ready } from '../types/wire.ts';
import { VpcError } from './error.ts';
import { Wire } from './wire.ts';

export type Door = { platform: Platform; initData: string };
export type Greeted = { wire: Wire; hello: Hello };

const PROTOCOL = 1;
const NUMBER_S = 5 * 60;
const LOGIN_MS = 30_000;     // the slow hash, and others that sign in at the same time
const SWEEP_MS = 2000;       // the PC looks every second for numbers that ran out; the rest is the way here

/** Opens a socket and waits for the PC to say who it is. Until then nothing is sent. */
export async function greet(pc: Pc): Promise<Greeted> {
  const wire = new Wire(pc.host, pc.name);
  try {
    const hello = await wire.hello;
    if (hello.v !== PROTOCOL) throw new VpcError('failed', `${pc.name} and this page do not fit.`, { outdated: hello.v > PROTOCOL ? 'app' : 'pc' });
    if (hello.host !== pc.host) throw new VpcError('failed', `Another PC answered under the address of ${pc.name}.`);
    return { wire, hello };
  } catch (error) {
    wire.close();
    throw error;
  }
}

/** `init_data` goes along only where Telegram gave it, exactly as it came. */
const initData = (door: Door) => (door.initData ? { init_data: door.initData } : {});

/** `pass`: a browser that signed in at another PC goes in with the pass of that PC, and says which key it is (25.3). */
export async function authenticate({ wire, hello }: Greeted, pc: Pc, pairing: Pairing, door: Door, pass?: string): Promise<Ready> {
  const sig = await sign(pairing.key, lp('vpc1 auth', pc.host, unb64u(hello.nonce)));
  wire.send({ t: 'auth', device: pairing.device, sig, platform: door.platform, ...initData(door),
    ...(pass ? { pub: b64u(pairing.key.pub), pass } : {}) });
  const ready = await wire.expect('ready') as unknown as Ready;
  if (ready.root_pub !== b64u(pairing.rootPub)) {
    throw new VpcError('key_changed', `${pc.name} shows another key than the one this device knows.`, { refused: true });
  }
  return ready;
}

/**
 * Contracts 25.2: the name and the password, sealed for this socket and for this browser's key. Gives the id under which
 * the PC keeps this browser now; after it, `auth` goes over the same socket.
 */
export async function loginByPassword(
  { wire, hello }: Greeted, key: DeviceKey, rootPub: Bytes,
  who: { user: string; password: string; own: boolean; window?: string; browser: string; os: string },
): Promise<string> {
  const nonce = unb64u(hello.nonce);
  const { user, password, window: code, browser, os, own } = who;
  wire.send({
    t: 'login', pub: b64u(key.pub), sig: await sign(key, lp('vpc1 login try', hello.host, nonce)), browser, os, own,
    ...(code ? { window: code } : {}), seal: await sealLogin(rootPub, nonce, hello.host, key.pub, user, password),
  });
  return (await wire.expect('signed_in', LOGIN_MS)).device;
}

/** Contracts 5.2: both sides prove that they know the code, and the PC's key is pinned. */
export async function pairByCode({ wire, hello }: Greeted, pc: Pc, key: DeviceKey, code: string, label: string, door: Door): Promise<Pairing> {
  const secret = codeBytes(code);
  // The fields send 26 characters only: what fails then is the last one, of which a code uses three bits.
  if (!secret) throw new VpcError('bad_args', 'That is not a code: its last character is wrong. Check it, or ask for a new one.');
  const host = hello.host;
  wire.send({
    t: 'pair', pub: b64u(key.pub), label: [...label].slice(0, 40).join(''), platform: door.platform, ...initData(door),
    mac: await hmac(secret, lp('vpc1 pair', host, key.pub)),
  });
  const paired = await wire.expect('paired');
  const rootPub = unb64u(paired.root_pub);
  if (paired.mac !== await hmac(secret, lp('vpc1 pair ok', host, key.pub, rootPub))) {
    throw new VpcError('refused', `The answer did not come from ${pc.name}. Do not go on.`);
  }
  return { key, device: await deviceId(key.pub), rootPub, own: true };
}

/** A request that waits for its number, as it is kept over a reload. */
export type Asked = { req: string; number: string; until: number; rootPub: string; host: string };

/** Contracts 5.3, up to the number on the screen. */
export async function askByNumber(
  { wire, hello }: Greeted, key: DeviceKey, who: NumberWho,
): Promise<Asked> {
  const nB = random(32);
  const { window: code, ...about } = who;
  const commit = b64u(await sha256(lp('vpc1 web commit', hello.host, key.pub, nB)));
  wire.send({ t: 'web_begin', pub: b64u(key.pub), commit, ...(code ? { window: code } : {}) });
  const challenge = await wire.expect('web_challenge');
  wire.send({ t: 'web_reveal', req: challenge.req, n_b: b64u(nB), ...about });
  const wait = await wire.expect('web_wait');
  const left = wait.expires - Date.now() / 1000;
  return {
    req: challenge.req, rootPub: challenge.root_pub, host: hello.host,
    number: await webNumber(hello.host, key.pub, nB, unb64u(challenge.root_pub), unb64u(challenge.nonce_p)),
    // A clock that is wrong on this computer must not end the waiting at once.
    until: Date.now() + (left > 0 && left <= NUMBER_S ? left : NUMBER_S) * 1000,
  };
}

export async function resumeNumber({ wire, hello }: Greeted, key: DeviceKey, asked: Asked): Promise<void> {
  const sig = await sign(key, lp('vpc1 web resume', hello.host, unb64u(hello.nonce), asked.req));
  wire.send({ t: 'web_resume', req: asked.req, sig });
}

/** Waits for his answer on the phone. A number that ran out is answered like a no, so only the time tells the two apart. */
export async function numberAnswer(wire: Wire, key: DeviceKey, asked: Asked, own: boolean): Promise<Pairing> {
  const result = await wire.expect('web_result', Math.max(1000, asked.until - Date.now()));
  if (!result.approved) throw new VpcError('refused', 'Not allowed.', { refused: Date.now() < asked.until - SWEEP_MS });
  return { key, device: await deviceId(key.pub), rootPub: unb64u(asked.rootPub), own };
}

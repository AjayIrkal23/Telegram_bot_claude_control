import { b64u, lp, unb64u, utf8, type Bytes } from '../lib/bytes.ts';
import type { PassGrant, Seal } from '../types/wire.ts';
import { makeLoginKey, signWith, unsealLogin, verify, type RootKey } from './fakeKeys.ts';

/** The web login of a fake PC (contracts 25): the name and password it knows, and the passes it signs or takes. */
export type FakeWeb = { user: string; password: string; first?: 'phone' | 'pin'; held?: boolean; busy?: boolean };
export type Refusal = { code: string; msg?: string; extra?: object };

const HOUR = 3600;
export const now = () => Date.now() / 1000;
export const fail = (code: string, msg = '', extra = {}): never => { throw { code, msg, extra } satisfies Refusal; };
/** What a browser may run that has only signed in (25.4). */
export const LOOK_ONLY = new Set(['net.history', 'speed.history', 'push.get', 'auth.lock', 'auth.signout']);

export class FakeLogin {
  web: FakeWeb | null;
  /** The hosts that this PC gives passes for, with their root keys. */
  shows = new Map<string, string>();
  /** The login whose passes this PC takes. */
  trusts: FakeLogin | null = null;
  #key: { priv: CryptoKey; pub: Bytes } | null = null;

  /** The name of the PC, which its refusal says. */
  name: string;

  constructor(web: FakeWeb | null, name: string) {
    this.web = web;
    this.name = name;
  }

  /** Name and password of a `login`: throws what the PC answers instead. */
  async check(message: { pub: string; sig: string; seal: Seal }, root: RootKey, host: string, nonce: Bytes): Promise<void> {
    const pub = unb64u(message.pub);
    if (!await verify(pub, message.sig, lp('vpc1 login try', host, nonce))) fail('bad_signature', 'This browser could not prove itself.');
    const given = await unsealLogin(root, nonce, host, pub, message.seal).catch(() => fail('bad_args', 'The seal does not open.'));
    if (this.web?.held) fail('login_held', 'This password lets nobody in any more.');
    if (this.web?.busy) fail('busy', 'New places cannot sign in until tomorrow.', { why: 'day' });
    if (!this.web || given.user !== this.web.user || given.password !== this.web.password) fail('wrong_login', 'Name or password is wrong.');
  }

  async give(pub: Bytes, own: boolean, host: string): Promise<PassGrant> {
    const rootPub = this.shows.get(host) ?? fail('not_shown', `${this.name} gives no pass for that PC.`);
    this.#key ??= await makeLoginKey();
    const issued = Math.floor(now());
    const said = utf8(JSON.stringify({ v: 1, host, pub: b64u(pub), own, round: 1, iat: issued }));
    return { pass: `${b64u(said)}.${await signWith(this.#key.priv, lp('vpc1 pass', said))}`, root_pub: rootPub, until: issued + HOUR };
  }

  /** What a pass lets in, at the PC that takes it. */
  async take(pass: string, pub: string, host: string): Promise<{ until: number; own: boolean }> {
    const key = this.trusts && await this.trusts.publicKey();
    const [said, sig] = pass.split('.');
    if (!key || !await verify(key, sig, lp('vpc1 pass', unb64u(said)))) fail('pass_refused', 'This PC takes no such login.', { why: 'untrusted' });
    const found = JSON.parse(new TextDecoder().decode(unb64u(said)));
    if (found.host !== host || found.pub !== pub) fail('pass_refused', 'This PC takes no such login.', { why: 'untrusted' });
    if (now() - found.iat > HOUR) fail('pass_refused', 'That pass has run out. Sign in again.', { why: 'old' });
    return { until: found.iat + HOUR, own: found.own };
  }

  async publicKey(): Promise<Bytes> {
    return (this.#key ??= await makeLoginKey()).pub;
  }
}

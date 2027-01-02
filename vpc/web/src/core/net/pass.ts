/**
 * Passes (contracts 25.3): the PC whose page was signed in gives this browser a pass for each other PC that it shows. A
 * pass is good for an hour; the next one comes by itself ten minutes before.
 */
import { b64u, unb64u } from '../lib/bytes.ts';
import { deviceId } from '../lib/crypto.ts';
import type { Pc } from '../types/pc.ts';
import type { DeviceKey, Pairing, PassGrant } from '../types/wire.ts';
import { asVpcError, VpcError } from './error.ts';
import type { Keyring } from './keyring.ts';
import type { PcLink } from './link.ts';
import { sameKey } from './ways.ts';

/** A pass with the key that it is bound to. */
export type Grant = PassGrant & { key: DeviceKey; own: boolean };
export type PassSource = () => Promise<Grant | null>;

const RENEW_BEFORE_S = 10 * 60;
const SOONEST_MS = 30_000;
const AGAIN_MS = 60_000;
const LONGEST_MS = 2 ** 31 - 1;   // a browser fires at once for a longer wait, and a look lasts 30 days

/** The passes of one link: they are renewed on the socket that runs, so that nothing blinks. */
export class Passes {
  source: PassSource = async () => null;
  #timer = 0;
  #run = 0;                // a renewal that a stop or a newer one has overtaken changes nothing any more
  #send: (pass: string) => Promise<{ look_until: number }>;
  #looks: (until: number) => void;

  constructor(send: (pass: string) => Promise<{ look_until: number }>, looks: (until: number) => void) {
    this.#send = send;
    this.#looks = looks;
  }

  renewAt(lookUntil: number | null | undefined): void {
    this.stop();
    if (lookUntil) this.#waitFor((lookUntil - RENEW_BEFORE_S) * 1000);
  }

  #waitFor(time: number): void {
    const wait = time - Date.now();
    this.#timer = window.setTimeout(() => (wait > LONGEST_MS ? this.#waitFor(time) : void this.renew()),
      Math.min(LONGEST_MS, Math.max(SOONEST_MS, wait)));
  }

  async renew(): Promise<void> {
    this.stop();
    const run = this.#run;
    try {
      const grant = await this.source();
      if (!grant || run !== this.#run) return;
      const { look_until: until } = await this.#send(grant.pass);
      if (run !== this.#run) return;
      this.#looks(until);
      this.renewAt(until);
    } catch {
      if (run === this.#run) this.#timer = window.setTimeout(() => void this.renew(), AGAIN_MS);
    }
  }

  stop(): void {
    this.#run++;
    clearTimeout(this.#timer);
  }
}

export type Credentials = { pairing: Pairing | null; pass?: string; refusal?: { code: string; msg: string } };

/** What a link goes in with: what it was paired with, and the pass of the login PC while the page is signed in there. */
export async function credentials(pc: Pc, keyring: Keyring, passes: Passes): Promise<Credentials> {
  const known = await keyring.pairing(pc.host);
  let grant: Grant | null;
  try {
    grant = await passes.source();
  } catch (error) {
    const { code, msg } = asVpcError(error);
    return { pairing: known, ...(known ? {} : { refusal: { code, msg } }) };
  }
  if (!grant) return { pairing: known };
  if (!known) {
    const { key, own, pass, root_pub: rootPub } = grant;
    return { pairing: { key, own, device: await deviceId(key.pub), rootPub: unb64u(rootPub) }, pass };
  }
  // A pass counts for the key that signed in only; with another one this PC lets the browser in as it did before.
  if (!sameKey(known.key, grant.key)) return { pairing: known };
  if (grant.root_pub !== b64u(known.rootPub)) {
    throw new VpcError('key_changed', `${pc.name} has another key than the one this device knows.`, { refused: true });
  }
  return { pairing: known, pass: grant.pass };
}

/** The page's own PC, once signed in there, gives the other links their passes, and wakes those that are out. */
export function wirePasses(links: readonly PcLink[], ownName: string, keyring: Keyring): void {
  const own = links.find(({ pc }) => pc.name === ownName);
  if (!own) return;
  const others = links.filter((link) => link !== own);
  for (const link of others) {
    link.takePasses(async () => {
      if (own.get().lookUntil === null) return null;          // not signed in with the password
      const grant = await own.loginPass(link.pc.host);
      const mine = await keyring.pairing(own.pc.host);
      return mine ? { ...grant, key: mine.key, own: mine.own } : null;
    });
  }
  let signedIn = false;
  own.subscribe(() => {
    const now = own.get().lookUntil !== null;
    if (now && !signedIn) for (const link of others) if (!link.get().unlocked && link.get().lookUntil === null) void link.retry();
    signedIn = now;
  });
}

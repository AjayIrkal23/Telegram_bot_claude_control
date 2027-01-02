import { b64u, unb64u } from '../lib/bytes.ts';
import { browserAndOs } from '../telegram/telegram.ts';
import type { Pc } from '../types/pc.ts';
import type { DeviceKey, Pairing } from '../types/wire.ts';
import { VpcError } from './error.ts';
import { greet, loginByPassword, pairByCode, type Door, type Greeted } from './handshake.ts';
import type { Keyring } from './keyring.ts';

/** How this browser gets into one PC when it is not in yet, or only to look. */
export type Way = {
  pc: Pc; keyring: Keyring; door: Door;
  /** Ends what `connect` has under way, so that it does not come in between. */
  begin: () => void;
  /** Logs in on the same socket; a failure there is told by the state of the link and tried again. */
  enter: (greeted: Greeted, pairing: Pairing) => Promise<void>;
};

/** Contracts 5.2. A browser that is known already keeps its key and whether it is only for today. */
export async function pairDevice({ pc, keyring, door, begin, enter }: Way, code: string, label: string): Promise<void> {
  begin();
  const known = await keyring.pairing(pc.host);
  const key = known?.key ?? await keyring.deviceKey();
  const greeted = await greet(pc);
  try {
    const pairing = { ...await pairByCode(greeted, pc, key, code, label, door), own: known?.own ?? true };
    await keyring.keep(pc.host, pairing);
    await enter(greeted, pairing);
  } catch (error) {
    greeted.wire.close();
    throw error;
  }
}

/**
 * Contracts 25.2: a new socket only now, because its greeting is good for a moment only. The key that the greeting shows
 * is pinned before anything is sealed to it; one that came by a code, a number or a pass wins over it.
 */
export async function signIn(
  { pc, keyring, begin, enter }: Way, user: string, password: string, own: boolean, code?: string,
): Promise<void> {
  begin();
  const known = await keyring.pairing(pc.host);
  const key: DeviceKey = known?.key ?? (own ? await keyring.deviceKey() : await keyring.todayKey());
  const greeted = await greet(pc);
  try {
    const { hello } = greeted;
    const rootPub = known?.rootPub ?? (hello.root_pub ? unb64u(hello.root_pub) : null);
    if (!rootPub) throw new VpcError('failed', `${pc.name} offers no sign in.`);
    const stays = known?.own ?? own;
    const device = await loginByPassword(greeted, key, rootPub, { user, password, own: stays, window: code, ...browserAndOs() });
    const pairing = { key, device, rootPub, own: stays };
    await keyring.keep(pc.host, pairing);
    await enter(greeted, pairing);
  } catch (error) {
    greeted.wire.close();
    throw error;
  }
}

/** Whether this PC has a name and a password: only its greeting is read, nothing is sent. */
export async function offered(pc: Pc): Promise<boolean> {
  return greet(pc).then(({ wire, hello }) => { wire.close(); return Boolean(hello.login); }, () => false);
}

/** The key that a pass is bound to is the one that signed in; a PC that knows this browser by another one keeps its own. */
export const sameKey = (one: DeviceKey, other: DeviceKey): boolean => b64u(one.pub) === b64u(other.pub);

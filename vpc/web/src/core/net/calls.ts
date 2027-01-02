import type { Bytes } from '../lib/bytes.ts';
import type { Again, LinkEvent, LinkState } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { Method, PassGrant, PasskeyOptions, Proof, Unlocked } from '../types/wire.ts';
import { forgetTypedPins } from '../pin/forget.ts';
import { VpcError } from './error.ts';
import { becameOf } from './lost.ts';
import { afterUnlock, withoutPrefs, withPrefs } from './state.ts';
import { newRid, type Talk } from './talk.ts';

const ACTIVE_MS = 30_000;
/** After these the connection stays and the app asks for the unlock again; the others (`off`, `revoked`) are followed by its end. */
const STAYS = new Set(['idle', 'expired', 'lock_all']);

/** The link behind the calls: the present talk, and the state that their answers change. */
type Core = {
  pc: Pc; talk: () => Talk | null; get: () => LinkState; set: (patch: Partial<LinkState>) => void; restart: () => void;
  emit: (event: LinkEvent) => void; hideChanges: () => void;
  /** The next session with this PC. */
  next: () => Promise<Talk>;
  /** This browser may not even look any more. */
  lookEnded: () => void;
  /** Ends this session and takes a new one. */
  reopen: () => void;
};

/** What the app asks of a PC, with what each answer says about the unlock. */
export class Calls {
  #core: Core;
  #activeAt = 0;
  #opening = 0;          // unlocks of this window that have no answer yet

  constructor(core: Core) {
    this.#core = core;
  }

  request = async (act: string, args: object): Promise<any> => {
    const { rid, lost } = this.#tap(act);
    const data = await this.#watch((talk) => talk.request(act, args, rid, lost));
    if (act === 'vpc.prefs.set') this.#saved(args as { key: string; value: string });
    return data;
  };

  /** One tap: its own id, and what to do when the line breaks before its answer. A PC notes only what changes something. */
  #tap(act: string) {
    const rid = newRid();
    const tapped = Date.now();
    const changes = this.#core.get().actions.get(act)?.level !== 'L';
    return { rid, lost: !changes ? undefined : (error: unknown) => (error instanceof VpcError && error.code === 'offline'
      ? becameOf(this.#core.pc, rid, tapped, error, this.#core.next) : Promise.reject(error)) };
  }

  loginPass = (host: string): Promise<PassGrant> => this.#watch((talk) => talk.ask({ t: 'login_pass', host }));

  #saved({ key, value }: { key: string; value: string }): void {
    const state = this.#core.get();
    if (state.unlocked) this.#core.set(withPrefs(state, { ...state.ready?.prefs, [key]: JSON.parse(value) }));
  }

  root = async (act: string, args: object, proof?: Proof): Promise<any> => {
    const { rid, lost } = this.#tap(act);
    const data = await this.#watch((talk) => talk.root(act, args, proof, rid, lost));
    if (act === 'auth.bio.remove') this.#method('bio', false);
    return data;
  };

  passkeyOptions = (): Promise<PasskeyOptions> => this.#watch((talk) => talk.passkeyOptions());

  unlock = async (proof: Proof, once?: boolean) => {
    const answer = await this.#opened(this.#watch((talk) => talk.unlock(proof, once)));
    if (proof.passkey) this.#method('passkey', true);
    return answer;
  };
  setPin = (pin: Bytes) => this.#opened(this.#watch((talk) => talk.setPin(pin).catch((error) => {
    if (error?.extra?.pinStored) this.#core.set({ pinSet: true });
    throw error;
  })));

  async #opened<T extends Unlocked & { again?: Again }>(answer: Promise<T>): Promise<T> {
    this.#opening += 1;
    const unlocked = await answer.finally(() => { this.#opening -= 1; });
    if (unlocked.unlocked_until) {
      this.#core.set(afterUnlock(this.#core.get(), unlocked.unlocked_until));
      this.#core.restart();
    }
    const { again } = unlocked;
    if (!again) return unlocked;
    const use = async <R>(method: Method, send: () => Promise<R>): Promise<R> => {
      if (!this.#core.get().unlocked) throw new VpcError('locked', `${this.#core.pc.name} is locked.`);
      const answered = await this.#watch(send);
      this.#method(method, true);
      return answered;
    };
    return { ...unlocked, again: { ...again, enrol: () => use('bio', again.enrol), addPasskey: (made) => use('passkey', () => again.addPasskey(made)) } };
  }

  active = (): void => {
    const { switches, unlocked, unlockedUntil } = this.#core.get();
    const talk = this.#core.talk();
    if (!talk || !unlocked || Date.now() - this.#activeAt < ACTIVE_MS) return;
    this.#activeAt = Date.now();
    try {
      talk.wire.send({ t: 'active' });
    } catch { return; }
    const idle = Number(switches.idle_minutes ?? 15) * 60;
    const now = Date.now() / 1000;
    // Only an unlock that ends for want of use is prolonged by using it. The PC alone knows the end; this is what he sees.
    if (unlockedUntil && unlockedUntil - now <= idle) this.#core.set({ unlockedUntil: now + idle });
  };

  /** The PC gives these after an unlock: one of this window, or one in another window of this device, which shares it. */
  prefs(prefs: Record<string, unknown>): void {
    this.#core.set(withPrefs(this.#core.get(), prefs));
    const { unlocked, ready } = this.#core.get();
    if (unlocked || this.#opening || !ready) return;
    // shortcut: ending the old session cuts a download of a root file that outlived the idle lock in this window. Once the PC
    // sends the epoch and the end of the unlock with `prefs`, take them from there and keep the session.
    this.#core.reopen();      // the other window's unlock: its epoch (6.2) and its end come with the `ready` of a new session
  }

  /** The PC ended the unlock. */
  locked(reason: string): void {
    this.#core.talk()?.forget();
    if (reason === 'lock_all') forgetTypedPins();          // also when the button was on another device, or in the chat
    const { unlocked, ready } = this.#core.get();
    const forgotten = withoutPrefs(this.#core.get());
    const web = ready?.device.door === 'web';
    if (reason === 'login') {      // this browser may not even look any more: every topic has ended
      this.#core.set({ ...forgotten, unlocked: false, unlockedUntil: null, lookUntil: null, state: web ? 'locked' : 'ready', jobs: [], ask: null });
      if (web) this.#core.hideChanges();
      this.#core.restart();
      this.#core.lookEnded();
      return;
    }
    if (!unlocked) { if (forgotten.ready) this.#core.set(forgotten); return; }
    // A locked page shows figures and the chat only, and the PC says nothing more of jobs and questions until the unlock.
    const shut = web && this.#core.get().lookUntil === null;
    this.#core.set({ ...forgotten, unlocked: false, unlockedUntil: null, state: shut ? 'locked' : 'ready', jobs: [], ask: null });
    if (web) this.#core.hideChanges();      // a locked browser does not even hear that one is over
    this.#core.restart();
    if (STAYS.has(reason)) this.#core.emit({ type: 'locked', reason });
  }

  #method(method: Method, on: boolean): void {
    const others = this.#core.get().methods.filter((one) => one !== method);
    this.#core.set({ methods: on ? [...others, method] : others });
  }

  async #watch<T>(use: (talk: Talk) => Promise<T>): Promise<T> {
    const talk = this.#core.talk();
    if (!talk) throw new VpcError('offline', `${this.#core.pc.name} is not connected.`);
    try {
      return await use(talk);
    } catch (error) {
      if (error instanceof VpcError && error.code === 'locked') this.locked('expired');
      if (error instanceof VpcError && error.code === 'need_pin_setup') this.#core.set({ pinSet: false });
      // The ways in have changed since `ready`: another window of this browser made a passkey.
      if (error instanceof VpcError && error.extra.methods) this.#core.set({ methods: error.extra.methods });
      throw error;
    }
  }
}

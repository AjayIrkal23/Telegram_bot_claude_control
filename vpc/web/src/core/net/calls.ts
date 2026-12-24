import type { Bytes } from '../lib/bytes.ts';
import type { LinkEvent, LinkState } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { Method, PasskeyOptions, Proof, Unlocked } from '../types/wire.ts';
import { VpcError } from './error.ts';
import { afterUnlock, withoutPrefs, withPrefs } from './state.ts';
import type { Talk } from './talk.ts';

const ACTIVE_MS = 30_000;

/** The link behind the calls: the present talk, and the state that their answers change. */
type Core = {
  pc: Pc; talk: () => Talk | null; get: () => LinkState; set: (patch: Partial<LinkState>) => void; restart: () => void;
  emit: (event: LinkEvent) => void;
};

/** What the app asks of a PC, with what each answer says about the unlock. */
export class Calls {
  #core: Core;
  #activeAt = 0;

  constructor(core: Core) {
    this.#core = core;
  }

  request = async (act: string, args: object): Promise<any> => {
    const data = await this.#watch((talk) => talk.request(act, args));
    if (act === 'vpc.prefs.set') this.#saved(args as { key: string; value: string });
    return data;
  };

  #saved({ key, value }: { key: string; value: string }): void {
    const state = this.#core.get();
    if (state.unlocked) this.#core.set(withPrefs(state, { ...state.ready?.prefs, [key]: JSON.parse(value) }));
  }

  root = async (act: string, args: object, proof?: Proof): Promise<any> => {
    const data = await this.#watch((talk) => talk.root(act, args, proof));
    if (act === 'auth.bio.remove') this.#method('bio', false);
    return data;
  };

  passkeyOptions = (): Promise<PasskeyOptions> => this.#watch((talk) => talk.passkeyOptions());

  passkeyRegister = async (answer: Record<string, unknown>): Promise<void> => {
    await this.#watch((talk) => talk.ask({ t: 'passkey_register', ...answer }));
    this.#method('passkey', true);
  };

  unlock = (proof: Proof, enrol?: boolean) => this.#opened(this.#watch((talk) => talk.unlock(proof, enrol)));
  setPin = (pin: Bytes) => this.#opened(this.#watch((talk) => talk.setPin(pin)));

  async #opened<T extends Unlocked & { enrol?: () => Promise<string> }>(answer: Promise<T>): Promise<T> {
    const unlocked = await answer;
    if (unlocked.unlocked_until) {
      this.#core.set(afterUnlock(this.#core.get(), unlocked.unlocked_until));
      this.#core.restart();
    }
    const { enrol } = unlocked;
    if (!enrol) return unlocked;
    return { ...unlocked, enrol: async () => { const token = await enrol(); this.#method('bio', true); return token; } };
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

  /** The PC ended the unlock. */
  locked(reason: string): void {
    const { unlocked, ready } = this.#core.get();
    const forgotten = withoutPrefs(this.#core.get());
    // The PC gives them to every window of the device that he unlocks, also to one that has not noticed the unlock.
    if (!unlocked) { if (forgotten.ready) this.#core.set(forgotten); return; }
    this.#core.set({ ...forgotten, unlocked: false, unlockedUntil: null, state: ready?.device.door === 'web' ? 'locked' : 'ready' });
    this.#core.restart();
    this.#core.emit({ type: 'locked', reason });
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
      throw error;
    }
  }
}

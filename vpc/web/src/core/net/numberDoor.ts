import { makeDeviceKey } from '../lib/crypto.ts';
import type { Pc } from '../types/pc.ts';
import type { DeviceKey, NumberAsk, NumberWho, Pairing } from '../types/wire.ts';
import { asVpcError, isRefusal } from './error.ts';
import { askByNumber, greet, numberAnswer, resumeNumber, type Asked, type Greeted } from './handshake.ts';
import type { Keyring } from './keyring.ts';
import type { Wire } from './wire.ts';

type Hooks = {
  show: (ask: NumberAsk | null) => void;
  /** Goes on with `auth` on the same socket: its greeting is still good, and the session starts unlocked. */
  connected: (greeted: Greeted, pairing: Pairing) => Promise<void>;
};

const RETRY_MS = 2000;

/** A browser that is let in by its number (contracts 5.3): shows it, waits for the phone, and goes on waiting after a reload. */
export class NumberDoor {
  #pc: Pc;
  #keyring: Keyring;
  #hooks: Hooks;
  #run = 0;
  #wire: Wire | null = null;

  constructor(pc: Pc, keyring: Keyring, hooks: Hooks) {
    this.#pc = pc;
    this.#keyring = keyring;
    this.#hooks = hooks;
  }

  async ask(who: NumberWho): Promise<void> {
    this.cancel();
    const run = this.#run;
    let wire: Wire | null = null;
    try {
      const greeted = await greet(this.#pc);
      wire = greeted.wire;
      if (run !== this.#run) { wire.close(); return; }          // given up, or asked anew: nobody may be asked for this one
      this.#wire = wire;
      // A browser that is known here already (it signed in with the password) keeps its key, so that it keeps its place,
      // and its `own`: what is only for today stays so, whatever the sheet of the number says (25.4).
      const known = await this.#keyring.pairing(this.#pc.host);
      const own = known?.own ?? who.own;
      const key = known?.key ?? (own ? await this.#keyring.deviceKey() : await makeDeviceKey());
      const asked = await askByNumber(greeted, key, { ...who, own });
      if (run !== this.#run) return;
      if (own) this.#save(asked);
      this.#hooks.show({ number: asked.number, until: asked.until, own, state: 'waiting' });
      void this.#wait(run, greeted, key, asked, own);
    } catch (error) {
      wire?.close();
      if (run === this.#run) throw error;
    }
  }

  /** After a reload; "Only for today" has no key to go on with. */
  async resume(): Promise<void> {
    const asked = this.#saved();
    if (!asked || this.#wire) return;
    const run = ++this.#run;
    this.#hooks.show({ number: asked.number, until: asked.until, own: true, state: 'waiting' });
    await this.#again(run, await this.#keyring.deviceKey(), asked, true);
  }

  cancel(): void {
    this.#run += 1;
    this.#wire?.close();
    this.#wire = null;
    this.#save(null);
    this.#hooks.show(null);
  }

  async #wait(run: number, greeted: Greeted, key: DeviceKey, asked: Asked, own: boolean): Promise<void> {
    try {
      const pairing = await numberAnswer(greeted.wire, key, asked, own);
      if (run !== this.#run) return;
      this.#save(null);
      await this.#keyring.keep(this.#pc.host, pairing);
      await this.#hooks.connected(greeted, pairing);
      this.#wire = null;
      this.#hooks.show(null);
    } catch (error) {
      greeted.wire.close();
      if (run !== this.#run) return;
      const trouble = asVpcError(error);
      const { code, extra } = trouble;
      const lost = code === 'offline' || (Boolean(extra.refused) && !isRefusal(trouble));
      if (lost && Date.now() < asked.until) window.setTimeout(() => void this.#again(run, key, asked, own), RETRY_MS);
      else this.#over(asked, own, code === 'refused' && extra.refused ? 'refused' : 'expired');
    }
  }

  async #again(run: number, key: DeviceKey, asked: Asked, own: boolean): Promise<void> {
    if (run !== this.#run) return;
    try {
      const greeted = await greet(this.#pc);
      if (run !== this.#run) { greeted.wire.close(); return; }
      this.#wire = greeted.wire;
      await resumeNumber(greeted, key, asked);
      await this.#wait(run, greeted, key, asked, own);
    } catch {
      if (run !== this.#run) return;
      if (Date.now() < asked.until) window.setTimeout(() => void this.#again(run, key, asked, own), RETRY_MS);
      else this.#over(asked, own, 'expired');
    }
  }

  #over(asked: Asked, own: boolean, state: 'refused' | 'expired'): void {
    this.#wire = null;
    this.#save(null);
    this.#hooks.show({ number: asked.number, until: asked.until, own, state });
  }

  #name = () => `vpc.number.${this.#pc.host}`;

  /** The number and the request, nothing secret: without the key of this browser they open nothing. */
  #save(asked: Asked | null): void {
    try {
      if (asked) sessionStorage.setItem(this.#name(), JSON.stringify(asked));
      else sessionStorage.removeItem(this.#name());
    } catch { /* then a reload starts over */ }
  }

  #saved(): Asked | null {
    try {
      const asked = JSON.parse(sessionStorage.getItem(this.#name()) ?? 'null') as Asked | null;
      return asked && asked.until > Date.now() ? asked : null;
    } catch {
      return null;
    }
  }
}

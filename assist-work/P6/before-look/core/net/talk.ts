import { lp, utf8, type Bytes } from '../lib/bytes.ts';
import { seal, sha256, sign } from '../lib/crypto.ts';
import type { Pc } from '../types/pc.ts';
import type { Message, Pairing, PasskeyOptions, Proof, Ready, Sealed, Unlocked } from '../types/wire.ts';
import { VpcError } from './error.ts';
import type { Wire } from './wire.ts';

type Pending = { resolve: (data: any) => void; reject: (error: VpcError) => void; timer: number; sent: number };

const ANSWER_MS = 90_000;            // a speed test takes 25 s, a simulated upgrade longer
const MAX_MESSAGE = 4 * 1024 * 1024;  // contracts 5

/** The talk with a PC after `ready`: numbered requests, and in their order the signatures and seals of contracts 6. */
export class Talk {
  readonly ready: Ready;
  readonly wire: Wire;
  #pc: Pc;
  #pairing: Pairing;
  #id = 0;
  #seq = 0;
  #clock = 0;
  #pending = new Map<number, Pending>();
  #line: Promise<unknown> = Promise.resolve();
  #onRoundTrip: (ms: number) => void;

  constructor(pc: Pc, pairing: Pairing, wire: Wire, ready: Ready, onRoundTrip: (ms: number) => void) {
    this.#pc = pc;
    this.#pairing = pairing;
    this.wire = wire;
    this.ready = ready;
    this.#onRoundTrip = onRoundTrip;
  }

  nextId = (): number => ++this.#id;

  ask(message: object, id = this.nextId()): Promise<any> {
    return new Promise((resolve, reject) => {
      const timer = window.setTimeout(() => {
        this.#pending.delete(id);
        reject(new VpcError('timeout', `${this.#pc.name} has not answered.`));
      }, ANSWER_MS);
      this.#pending.set(id, { resolve, reject, timer, sent: performance.now() });
      try {
        const text = JSON.stringify({ ...message, id });
        if (text.length * 3 > MAX_MESSAGE && utf8(text).length > MAX_MESSAGE) {
          throw new VpcError('bad_args', 'This is too long to send in one piece: at most 4 MB.');
        }
        this.wire.send(text);
      } catch (error) {
        clearTimeout(timer);
        this.#pending.delete(id);
        reject(error);
      }
    });
  }

  /** False when nobody waits for it: then it is about a topic (contracts 10.4). */
  answer(message: Message): boolean {
    const pending = this.#pending.get(message.id!);
    if (!pending) return false;
    this.#pending.delete(message.id!);
    clearTimeout(pending.timer);
    if (message.ok) pending.resolve(message.data);
    else pending.reject(errorOf(message));
    return true;
  }

  subscribe(topic: string, args: object, id: number): Promise<unknown> {
    const sent = performance.now();
    return this.ask({ t: 'sub', topic, args }, id).then(() => this.#onRoundTrip(performance.now() - sent));
  }

  request(act: string, args: object): Promise<any> {
    return this.ask({ t: 'req', act, args });
  }

  /** `seq` has to rise in the order of sending, so building and signing happen one after the other; the waiting does not. */
  async root(act: string, args: object, proof?: Proof): Promise<any> {
    const { sealed, answer } = await this.#inLine(async () => {
      const sealed = proof ? await this.#seal(proof) : null;
      return { sealed, answer: await this.#signed(act, args, sealed) };
    });
    const data = await answer.sent;
    return sealed && data?.reply ? sealed.open(data.reply) : data;
  }

  /** Sends it; the answer is wrapped, because a promise returned from here would be waited for. */
  async #signed(act: string, args: object, sealed: Sealed | null): Promise<{ sent: Promise<any> }> {
    const body = JSON.stringify({ sid: this.ready.sid, seq: ++this.#seq, act, args, ...(sealed ? { seal: sealed.seal } : {}) });
    const sig = await sign(this.#pairing.key, lp('vpc1 act', this.#pc.host, await sha256(utf8(body))));
    return { sent: this.ask({ t: 'root', body, sig }) };
  }

  async unlock(proof: Proof, enrol = false): Promise<Unlocked & { bio?: string; enrol?: () => Promise<string> }> {
    const { first, second, answer } = await this.#inLine(async () => {
      const again = enrol && proof.pin ? proof.pin.slice() : null;
      const first = await this.#seal(proof);
      const second = again && await this.#seal({ pin: again });
      return { first, second, answer: this.ask({ t: 'unlock', seal: first.seal }) };
    });
    const unlocked = await answer as Unlocked;
    return {
      ...unlocked,
      ...(unlocked.reply ? { bio: (await first.open(unlocked.reply)).bio as string } : {}),
      ...(second && unlocked.unlocked_until ? { enrol: () => this.#enrol(second) } : {}),
    };
  }

  /** The first PIN of a PC, and the unlock with it. Both are sealed at once, so that the PIN need not wait for the answer. */
  async setPin(pin: Bytes): Promise<Unlocked & { enrol?: () => Promise<string> }> {
    const { unlock, enrol, answer } = await this.#inLine(async () => {
      const [again, once] = [pin.slice(), pin.slice()];
      const set = await this.#seal({ new_pin: pin });
      const [unlock, enrol] = [await this.#seal({ pin: again }), await this.#seal({ pin: once })];
      return { unlock, enrol, answer: await this.#signed('auth.pin.set', {}, set) };
    });
    await answer.sent;
    const unlocked = await this.ask({ t: 'unlock', seal: unlock.seal }) as Unlocked;
    return { ...unlocked, enrol: () => this.#enrol(enrol) };
  }

  async #enrol(sealed: Sealed): Promise<string> {
    const { reply } = await this.ask({ t: 'bio_enroll', seal: sealed.seal });
    return (await sealed.open(reply)).bio as string;
  }

  passkeyOptions(): Promise<PasskeyOptions> {
    return this.ask({ t: 'passkey_options' });
  }

  end(): void {
    for (const pending of this.#pending.values()) {
      clearTimeout(pending.timer);
      pending.reject(new VpcError('offline', `The connection to ${this.#pc.name} ended before it answered.`));
    }
    this.#pending.clear();
  }

  #seal(proof: Proof): Promise<Sealed> {
    this.#clock = Math.max(Date.now(), this.#clock + 1);
    return seal(this.#pairing.rootPub, this.ready.sid, this.#pc.host, this.#clock, proof);
  }

  #inLine<T extends object>(work: () => Promise<T>): Promise<T> {
    const turn = this.#line.then(work);
    this.#line = turn.catch(() => {});
    return turn;
  }
}

export const errorOf = (message: Message): VpcError => new VpcError(message.code, message.msg ?? '', message.extra);

const PULSE_ANSWER_MS = 6000;

/** A phone that slept, or a network that vanished, leaves a socket that looks open. Asking tells, and measures the way. */
export function pulse(talk: Talk, dead: () => void): void {
  const id = talk.nextId();
  const timer = window.setTimeout(dead, PULSE_ANSWER_MS);
  void talk.subscribe('identity', {}, id).catch(() => {}).finally(() => {
    clearTimeout(timer);
    if (!talk.wire.closed) talk.wire.send({ t: 'unsub', id });
  });
}

import { b64u, lp, utf8, type Bytes } from '../lib/bytes.ts';
import { random, seal, sha256, sign } from '../lib/crypto.ts';
import type { Again } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { Message, Pairing, PasskeyOptions, Proof, Sealed, Unlocked } from '../types/wire.ts';
import { VpcError } from './error.ts';
import type { Wire } from './wire.ts';

type Pending = { resolve: (data: any) => void; reject: (error: VpcError) => void; timer: number; sent: number };
/** The PIN that was just right, sealed once more (`Again`), and the number of that seal. */
type Along = { sealed: Sealed; number: number };
/** Gets the answer of a tap whose line broke, or says what became of it (net/lost.ts). */
export type Lost = (error: unknown) => Promise<any>;

/** Random and new for each tap: with it a PC can be asked later what became of it (contracts 5.4). */
export const newRid = (): string => b64u(random(9));
const raise: Lost = (error) => Promise.reject(error);

const ANSWER_MS = 90_000;            // a speed test takes 25 s, a simulated upgrade longer
const MAX_MESSAGE = 4 * 1024 * 1024;  // contracts 5
const ALONG_MS = 120_000;             // a sheet that was left open must not give whoever comes next what asks for his PIN

/** The talk with a PC after `ready`: numbered requests, and in their order the signatures and seals of contracts 6. */
export class Talk {
  readonly wire: Wire;
  #sid: string;
  #pc: Pc;
  #pairing: Pairing;
  #epoch: string;
  #id = 0;
  #seq = 0;
  #clock = 0;
  #along: Along | null = null;
  #pending = new Map<number, Pending>();
  #line: Promise<unknown> = Promise.resolve();
  #onRoundTrip: (ms: number) => void;

  constructor(pc: Pc, pairing: Pairing, wire: Wire, { sid, epoch }: { sid: string; epoch: string }, onRoundTrip: (ms: number) => void) {
    this.#pc = pc;
    this.#pairing = pairing;
    this.wire = wire;
    this.#sid = sid;
    this.#epoch = epoch;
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

  request(act: string, args: object, rid = newRid(), lost: Lost = raise): Promise<any> {
    return this.ask({ t: 'req', rid, act, args }).catch(lost);
  }

  /** After a new connection: what became of a message whose answer was lost; `age`: seconds since the tap. */
  became(rid: string, age: number): Promise<any> {
    return this.ask({ t: 'answer', rid, age });
  }

  /** `seq` has to rise in the order of sending, so building and signing happen one after the other; the waiting does not. */
  async root(act: string, args: object, proof?: Proof, rid = newRid(), lost: Lost = raise): Promise<any> {
    const { sealed, answer } = await this.#inLine(async () => {
      const sealed = proof ? await this.#seal(proof) : null;
      return { sealed, answer: await this.#signed(act, args, sealed, rid) };
    });
    const data = await answer.sent.catch(lost);
    return sealed && data?.reply ? sealed.open(data.reply) : data;
  }

  /** Sends it; the answer is wrapped, because a promise returned from here would be waited for. */
  async #signed(act: string, args: object, sealed: Sealed | null, rid: string): Promise<{ sent: Promise<any> }> {
    const body = JSON.stringify({ sid: this.#sid, seq: ++this.#seq, epoch: this.#epoch, act, args, ...(sealed ? { seal: sealed.seal } : {}) });
    const sig = await sign(this.#pairing.key, lp('vpc1 act', this.#pc.host, await sha256(utf8(body))));
    return { sent: this.ask({ t: 'root', rid, body, sig }) };
  }

  /** The PC gives a new epoch with every unlock: what was signed before the last lock does not count (contracts 6.2). */
  #unlocked(answer: Unlocked): Unlocked {
    if (answer.epoch) this.#epoch = answer.epoch;
    return answer;
  }

  async unlock(proof: Proof, once = false): Promise<Unlocked & { bio?: string; again?: Again }> {
    const { first, along, answer } = await this.#inLine(async () => {
      const pin = once && proof.pin ? proof.pin.slice() : null;
      const first = await this.#seal(proof);
      const along = pin && { sealed: await this.#seal({ pin }), number: this.#clock };
      return { first, along, answer: this.ask({ t: 'unlock', seal: first.seal }) };
    });
    const unlocked = this.#unlocked(await answer as Unlocked);
    return {
      ...unlocked,
      ...(unlocked.reply ? { bio: (await first.open(unlocked.reply)).bio as string } : {}),
      ...(along && unlocked.unlocked_until ? { again: this.#again(along) } : {}),
    };
  }

  /** The first PIN of a PC, and the unlock with it. Both are sealed at once, so that the PIN need not wait for the answer. */
  async setPin(pin: Bytes): Promise<Unlocked & { again?: Again }> {
    const { unlock, along, answer } = await this.#inLine(async () => {
      const [first, second] = [pin.slice(), pin.slice()];
      const set = await this.#seal({ new_pin: pin });
      const unlock = await this.#seal({ pin: first });
      const along = { sealed: await this.#seal({ pin: second }), number: this.#clock };
      return { unlock, along, answer: await this.#signed('auth.pin.set', {}, set, newRid()) };
    });
    await answer.sent;
    // From here on the PIN is stored: what fails now is only the unlock, and it says so.
    const opened = await this.ask({ t: 'unlock', seal: unlock.seal }).catch((error: VpcError) => {
      throw new VpcError(error.code, error.msg, { ...error.extra, pinStored: true });
    });
    const unlocked = this.#unlocked(opened as Unlocked);
    return { ...unlocked, again: this.#again(along) };
  }

  /** After the unlock with this PIN. The functions keep only the number: `#along` alone holds the seal. */
  #again(along: Along): Again {
    const { number } = along;
    if (number === this.#clock) this.#along = along;        // else something was sealed meanwhile, and the PC takes only the newest
    window.setTimeout(() => { if (this.#along?.number === number) this.forget(); }, ALONG_MS);
    const take = (): Sealed => {
      if (this.#along?.number !== number) throw new VpcError('bad_args', 'Type the PIN once more.');       // the PC's code for an old seal
      return this.#along.sealed;
    };
    return {
      enrol: async () => {
        const along = take();
        const { reply } = await this.ask({ t: 'bio_enroll', seal: along.seal });
        return (await along.open(reply)).bio as string;
      },
      addPasskey: async (made) => {
        const { sent } = await this.#inLine(async () => this.#signed('passkey_register', made, take(), newRid()));
        await sent;
      },
      // By the clock too: the timer stands still while the device sleeps.
      fresh: () => !this.wire.closed && this.#along?.number === number && Date.now() - number < ALONG_MS,
    };
  }

  /** Whoever finds this page after a lock must not find the PIN in it: it would undo "Lock everything" (contracts 7). */
  forget(): void {
    this.#along = null;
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
    this.forget();                        // the PC takes no older seal than this one
    this.#clock = Math.max(Date.now(), this.#clock + 1);
    return seal(this.#pairing.rootPub, this.#sid, this.#pc.host, this.#clock, proof);
  }

  #inLine<T extends object>(work: () => Promise<T>): Promise<T> {
    const turn = this.#line.then(work);
    this.#line = turn.then(() => {}, () => {});       // without its result: that would keep a seal in this page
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

import { runAct } from '../../core/act/runAct.tsx';
import { ticketSocket } from '../../core/net/address.ts';
import { asVpcError, VpcError } from '../../core/net/error.ts';
import { canPeer } from '../../core/net/peer.ts';
import { isVisible } from '../../core/state/visible.ts';
import type { Link } from '../../core/types/link.ts';
import { Line, type LineEvents } from './line/line.ts';

const AGAIN_MS = 3000;
const GIVE_UP_MS = 30_000;
const UNLOCK_OVER = 4001;
// The last two: the link asked the PC what became of a `talk.open` whose answer got lost. A ticket that nobody used does no harm.
const TRY_AGAIN = new Set(['offline', 'timeout', 'failed', 'not_done', 'unknown_end']);

export type DialEvents = Omit<LineEvents, 'gone'> & {
  /** A new line: numbers and the weak state begin anew. */
  opening(): void;
  /** The line broke; `redial` brings a new one. */
  lost(): void;
  /** There is no line, and none will come. */
  over(why: VpcError | 'lost'): void;
};

/** Gets the tickets and keeps one line (SPEC talk 5.5): a ticket every 3 s for 30 s after a loss, none while the app is away. */
export class Dialer {
  line: Line | null = null;
  #link: Link;
  #name: string | undefined;
  #on: DialEvents;
  #calling = false;
  #retry = 0;
  #giveUp = 0;
  #over = false;

  constructor(link: Link, name: string | undefined, on: DialEvents) { [this.#link, this.#name, this.#on] = [link, name, on]; }

  /** `again`: nobody has tapped "Talk", so no sheet opens and the PC may refuse after an End at it. */
  async call(again: boolean): Promise<void> {
    clearTimeout(this.#retry);
    this.#calling = true;
    let ticket: string;
    try {
      const args = { ...(this.#name ? { name: this.#name } : {}), rtc: canPeer(), ...(again ? { again } : {}) };
      ({ ticket } = await runAct(this.#link, 'talk.open', args, { quiet: again }));
    } catch (error) {
      const known = asVpcError(error);
      if (this.#over) return;
      if (again && TRY_AGAIN.has(known.code)) this.#later();
      else this.#on.over(known);
      return;
    } finally {
      this.#calling = false;
    }
    if (this.#over || !isVisible()) return;
    this.#on.opening();
    // The PC also refuses with 4001 a ticket whose session has ended. So it means the end of the unlock only once the PC has
    // spoken on this line; before that the next `talk.open` says `locked` if it is.
    let heard = false;
    try {
      this.line = new Line(ticketSocket(this.#link.pc.name, '/ws/talk', ticket), {
        message: (message) => { heard = true; this.#on.message(message); }, voice: this.#on.voice, rate: this.#on.rate,
        gone: (code) => this.#gone(code === UNLOCK_OVER && !heard ? 0 : code),
      });
    } catch (error) {
      this.#on.over(asVpcError(error));
    }
  }

  /** After a loss: at once, then every 3 s. */
  redial(): void {
    if (this.#giveUp) this.#later();
    else { this.#arm(); void this.call(true); }
  }

  /** The PC has been heard on the present line. */
  proven(): void {
    clearTimeout(this.#giveUp);
    this.#giveUp = 0;
  }

  /** The app is hidden. A socket that is still opening would not hear `pause`, so it goes. */
  pause(): void {
    clearTimeout(this.#retry);
    this.proven();
    if (this.line && !this.line.send({ t: 'pause' })) this.#drop();
  }

  resume(): void {
    if (this.line) {
      this.line.wake();
      this.line.send({ t: 'resume' });
    } else if (!this.#calling) this.redial();
  }

  stop(): void {
    this.#over = true;
    clearTimeout(this.#retry);
    this.proven();
    this.#drop();
  }

  #drop(): void {
    this.line?.close();
    this.line = null;
  }

  #gone(code: number): void {
    this.line = null;
    if (code === UNLOCK_OVER) this.#on.over(new VpcError('locked', `${this.#link.pc.name} is locked.`));
    else this.#on.lost();
  }

  #arm(): void { this.#giveUp ||= window.setTimeout(() => this.#on.over('lost'), GIVE_UP_MS); }

  #later(): void {
    if (!isVisible()) return;                              // `resume` dials
    this.#arm();
    clearTimeout(this.#retry);
    this.#retry = window.setTimeout(() => void this.call(true), AGAIN_MS);
  }
}

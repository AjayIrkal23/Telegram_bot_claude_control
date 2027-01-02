import type { FromPc, Path, ToPc } from '../types/wire.ts';
import type { Direct, DirectEvents } from './direct.ts';
import { Joiner } from './frames.ts';

/** What the line needs of a WebSocket. */
export type Socket = Pick<WebSocket, 'send' | 'close' | 'readyState' | 'bufferedAmount' | 'addEventListener'>;

export type LineEvents = {
  message(message: FromPc): void;
  media(path: Path, buffer: ArrayBuffer): void;
  direct(on: boolean): void;
  /** The path of the input broke: nobody knows what of it arrived. The next thing on the socket has to be `release`. */
  cut(): void;
  closed(): void;
};

const OPEN = 1;
const QUIET_MS = 800;
const LOOK_MS = 200;
const AFTER_LOSS_MS = [2000, 10_000, 60_000];     // the first is longer than the way through the server, so that no answer to the old offer comes later
const AFTER_FAILURE_MS = [10_000, 60_000];
const STEADY_MS = 30_000;             // it has stood for so long: it is a good path, and its loss the first one
const FULL = 2000;                    // bytes that wait: positions then wait too, and only the newest goes
const LARGEST = 20_000;               // characters of up to three bytes: the direct path breaks on a message of more than 64 KiB
const LONG_MS = 2000;                 // what is longer is on its way for so much longer

/**
 * One viewer's line to the PC: the socket, and beside it the direct path as soon as there is one. Every message takes one of them, so it
 * arrives once.
 *
 * **Input changes over only in a quiet moment.** What was sent over the socket is still on its way for a third of a second when the
 * direct path is there, which takes a tenth of that. A button let go over the new path would arrive before it was pressed over the old
 * one, and stay down. So the PC has to confirm the path, nothing may be held, and the socket has to be silent for `QUIET_MS`.
 */
export class Line {
  #socket: Socket;
  #on: LineEvents;
  #make: ((on: DirectEvents) => Direct) | null;
  #held: () => boolean;
  #direct: Direct | null = null;
  #confirmed = false;
  #input: Path = 'relay';
  #last = -Infinity;
  #look = 0;
  #retry = 0;
  #failures = 0;                      // it did not open
  #losses = 0;                        // it opened, and was gone again soon
  #openedAt = 0;

  constructor(socket: Socket, on: LineEvents, make: ((on: DirectEvents) => Direct) | null, held: () => boolean) {
    [this.#socket, this.#on, this.#make, this.#held] = [socket, on, make, held];
    socket.addEventListener('open', () => this.#offer());
    socket.addEventListener('message', ({ data }) => {
      if (typeof data === 'string') this.#heard(data, true);
      else if (data instanceof ArrayBuffer) on.media('relay', data);
    });
    socket.addEventListener('close', () => { this.#end(); on.closed(); });
  }

  /** Everything but positions and acknowledgements. */
  send(message: ToPc): void {
    const text = JSON.stringify(message);
    if (this.#input === 'direct' && text.length > LARGEST) {       // a long paste; what he does next may not overtake it
      this.#input = 'relay';
      this.#write(message);
      this.#last += LONG_MS;
      this.#consider();
      return;
    }
    if (this.#input === 'direct') {
      const sent = this.#try((direct) => direct.send(text));
      // A phone that is put away may freeze before the direct path has sent: these two also take the socket, and twice is once for the PC.
      if (sent && message.t !== 'pause' && message.t !== 'resume') return;
      if (message.t === 'btn' || message.t === 'key') return;     // `cut` has let go of everything: nothing may go down after it
    }
    this.#write(message);
  }

  position(x: number, y: number, sure: boolean): void {
    const message: ToPc = { t: 'mv', x, y };
    if (this.#input === 'direct') {
      const text = JSON.stringify(message);
      if (this.#try((direct) => (sure ? direct.send(text) : direct.toss(text)))) return;
    }
    this.#write(message);
  }

  /** Takes the path of the picture, because the PC measures that one with it. */
  ack(seq: number, path: Path): void {
    const text = JSON.stringify({ t: 'ack', seq } satisfies ToPc);
    if (path === 'direct' && this.#direct?.ready && this.#try((direct) => direct.send(text))) return;
    if (this.#socket.readyState === OPEN) this.#socket.send(text);
  }

  /** So much waits already that another position would only come later. */
  get full(): boolean {
    return (this.#input === 'direct' ? this.#direct?.waiting ?? 0 : this.#socket.bufferedAmount) > FULL;
  }

  close(): void {
    this.#end();
    this.#socket.close();
  }

  #write(message: ToPc): void {
    if (this.#socket.readyState !== OPEN) return;
    this.#last = Math.max(this.#last, performance.now());
    this.#socket.send(JSON.stringify(message));
  }

  #try(use: (direct: Direct) => void): boolean {
    try {
      use(this.#direct!);
      return true;
    } catch {                                 // it is closing, and nobody has told us yet
      this.#lost();
      return false;
    }
  }

  #heard(text: string, bySocket: boolean): void {
    let message: FromPc;
    try { message = JSON.parse(text); } catch { return; }
    if (bySocket && message.t === 'rtc') this.#direct?.hear(message);
    else if (bySocket && message.t === 'path') this.#path(message.via);
    else if (message.t === 'error' && message.code === 'no_rtc') { this.#make = null; this.#lost(); }
    else this.#on.message(message);
  }

  #path(via: Path): void {
    if (via === 'direct' && this.#direct) {
      this.#confirmed = true;
      if (this.#held()) this.#on.cut();       // the PC lets go at every change of path; what we pressed since then would stay down
      this.#consider();
      this.#tell();
    } else if (via === 'relay' && this.#confirmed) this.#lost();
  }

  #tell(): void { this.#on.direct(this.#confirmed && Boolean(this.#direct?.ready)); }

  #offer(): void {
    if (!this.#make || this.#direct) return;
    const joiner = new Joiner();
    let mine: Direct | null = null;
    const events: DirectEvents = {
      signal: (fields) => { if (this.#socket.readyState === OPEN) this.#socket.send(JSON.stringify({ t: 'rtc', ...fields })); },
      opened: () => { this.#failures = 0; this.#openedAt = performance.now(); this.#consider(); this.#tell(); },
      message: (text) => this.#heard(text, false),
      part: (buffer) => { const whole = joiner.add(buffer); if (whole) this.#on.media('direct', whole); },
      gone: () => { if (this.#direct === mine) this.#lost(); },
    };
    try { this.#direct = mine = this.#make(events); } catch { this.#make = null; }      // a browser that forbids it
  }

  #consider(): void {
    clearTimeout(this.#look);
    if (this.#input === 'direct' || !this.#confirmed || !this.#direct?.ready) return;
    const wait = this.#last + QUIET_MS - performance.now();
    if (wait > 0 || this.#socket.bufferedAmount || this.#held()) this.#look = window.setTimeout(() => this.#consider(), Math.max(wait, LOOK_MS));
    else this.#input = 'direct';
  }

  /** Back to the socket. A new offer later also tells a PC that has not noticed: it closes the old path and sends the picture here. */
  #lost(): void {
    const direct = this.#direct;
    const stood = Boolean(direct?.ready) || this.#confirmed;
    const carried = this.#input === 'direct';
    this.#direct = null;
    this.#confirmed = false;
    this.#input = 'relay';
    clearTimeout(this.#look);
    direct?.close();
    this.#tell();
    if (carried) this.#on.cut();
    // A network that lets the path open and then carries no picture: every new try would cost him seconds of a picture that stands still.
    if (stood && performance.now() - this.#openedAt > STEADY_MS) this.#losses = 0;
    const wait = stood ? AFTER_LOSS_MS[this.#losses++] : AFTER_FAILURE_MS[this.#failures++];
    clearTimeout(this.#retry);
    if (this.#make && wait) this.#retry = window.setTimeout(() => this.#offer(), wait);
  }

  #end(): void {
    clearTimeout(this.#look);
    clearTimeout(this.#retry);
    this.#make = null;
    this.#direct?.close();
    this.#direct = null;
    this.#input = 'relay';
  }
}

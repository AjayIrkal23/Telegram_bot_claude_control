import { VpcError } from '../../../core/index.ts';
import type { LineState, TermState } from '../types/term.ts';

const ACK = 16 * 1024;                  // contracts 13: so often the PC hears how much is drawn
const FRAME = 32 * 1024;                // of keys at once; the PC takes 64 KiB
const FIRST_WAIT = 400;
const LONGEST_WAIT = 8000;

export type LineNeed = {
  /** Asks the PC for a ticket. It is good once, so every connection needs a new one. */
  ticket(cols: number, rows: number): Promise<string>;
  open(ticket: string): WebSocket;
  size(): { cols: number; rows: number };
  write(data: Uint8Array, drawn: () => void): void;
  /** A new connection begins: the PC draws the whole screen anew. */
  reset(): void;
  /** Something was printed that he does not see, because the terminal is hidden. */
  unseen(): void;
};

/**
 * One terminal on its way to the page. The connection may break at any time: then it opens a new one, and tmux draws the screen as it is. Keys are never
 * kept for later: what he typed into a dead line must not run minutes after it.
 */
export class Line {
  #need: LineNeed;
  #state: LineState = { phase: 'connecting', title: '', state: null, status: null };
  #listeners = new Set<() => void>();
  #socket: WebSocket | null = null;
  #timer = 0;
  #wait = FIRST_WAIT;
  #allowed = false;                     // the PC is there and unlocked
  #hidden = false;
  #round = 0;                           // which connection this is: what an older one still says does not count
  #drawn = 0;
  #told = 0;

  constructor(need: LineNeed) { this.#need = need; }

  get = (): LineState => this.#state;
  subscribe = (listener: () => void) => { this.#listeners.add(listener); return () => { this.#listeners.delete(listener); }; };
  #set(patch: Partial<LineState>): void {
    this.#state = { ...this.#state, ...patch };
    this.#listeners.forEach((listener) => listener());
  }

  get #over(): boolean { return this.#state.phase === 'gone' || this.#state.phase === 'ended'; }

  /** What the session with the PC says now. */
  allow(ready: boolean, locked: boolean): void {
    if (ready === this.#allowed && ready) return;
    this.#allowed = ready;
    if (this.#over) return;
    if (ready) { this.#wait = FIRST_WAIT; void this.#connect(); return; }
    this.#drop();
    this.#set({ phase: locked ? 'locked' : 'away', why: undefined });
  }

  /** The unlock is over, and the picture is gone: so is what it says beside it. One that has ended is fetched again too, or he could not read it any more. */
  forget(): void { this.#set({ title: '', state: null, ...(this.#state.phase === 'ended' && { phase: 'away' }) }); }

  /** At once, also when it would have waited: he taps, or the page is in front again. */
  again(): void { if (this.#allowed && !this.#socket && !this.#over) { this.#wait = FIRST_WAIT; void this.#connect(); } }

  async #connect(): Promise<void> {
    this.#drop();
    const round = this.#round;
    this.#set({ phase: 'connecting' });
    let socket: WebSocket;
    try {
      const { cols, rows } = this.#need.size();
      const ticket = await this.#need.ticket(cols, rows);
      if (round !== this.#round) return;
      socket = this.#need.open(ticket);
    } catch (error) {
      if (round === this.#round) this.#failed(error);
      return;
    }
    this.#socket = socket;
    socket.binaryType = 'arraybuffer';
    socket.onmessage = ({ data }) => { if (round === this.#round) { if (typeof data === 'string') this.#told_(data); else this.#bytes(new Uint8Array(data), round); } };
    socket.onclose = () => { if (round === this.#round) { this.#socket = null; if (!this.#over) this.#later(); } };
  }

  #failed(error: unknown): void {
    const { code, msg } = error instanceof VpcError ? error : { code: 'offline', msg: '' };
    if (code === 'not_found') this.#set({ phase: 'gone' });
    else if (code === 'locked' || code === 'need_pin_setup') this.#set({ phase: 'locked' });
    else {
      this.#set({ why: code === 'offline' ? undefined : msg });
      this.#later();
    }
  }

  #later(): void {
    this.#set({ phase: 'away' });
    clearTimeout(this.#timer);
    if (!this.#allowed) return;
    this.#timer = window.setTimeout(() => { void this.#connect(); }, this.#wait);
    this.#wait = Math.min(this.#wait * 2, LONGEST_WAIT);
  }

  #drop(): void {
    this.#round += 1;
    clearTimeout(this.#timer);
    this.#socket?.close();
    this.#socket = null;
  }

  #told_(text: string): void {
    const { t, ...message } = JSON.parse(text);
    if (t === 'ok') {
      [this.#drawn, this.#told, this.#wait] = [0, 0, FIRST_WAIT];
      this.#need.reset();
      this.#set({ phase: 'open', title: message.title, status: null, why: undefined });
      this.resize(this.#need.size());        // it may have changed while the ticket was on its way
      this.seen();
    } else if (t === 'state') this.#set({ state: message as TermState });
    else if (t === 'exit' && !this.#over) {
      // One that a signal ended has no number, but it stays: the state before it says so. Without that it was closed.
      const ended = typeof message.status === 'number' ? message.status !== 0 : this.#state.state?.dead === true;
      this.#set({ phase: ended ? 'ended' : 'gone', status: message.status ?? null });
    } else if (t === 'error') this.#set(message.code === 'not_found' ? { phase: 'gone' } : { why: message.msg });      // the socket closes behind it
  }

  #bytes(data: Uint8Array, round: number): void {
    if (this.#hidden) this.#need.unseen();
    this.#need.write(data, () => {
      if (round !== this.#round) return;
      this.#drawn += data.length;
      this.#ack(ACK);
    });
  }

  /** While it is hidden nothing is acknowledged: the PC then stops by itself after 128 KiB, and tmux draws the screen anew when he looks again. */
  #ack(from: number): void {
    if (this.#hidden || this.#drawn - this.#told < from) return;
    this.#told = this.#drawn;
    this.#say({ t: 'ack', n: this.#drawn });
  }

  #say(message: object): void { if (this.#socket?.readyState === WebSocket.OPEN) this.#socket.send(JSON.stringify(message)); }

  hide(hidden: boolean): void {
    this.#hidden = hidden;
    this.#ack(1);
    this.seen();
  }

  /** The PC tells his phones that a long command has ended, unless he can see it. A connection says nothing about that: hidden tabs keep theirs. */
  seen(): void { this.#say({ t: 'seen', on: !this.#hidden && !document.hidden }); }

  /** False: nobody is there who could take them. */
  send(data: Uint8Array): boolean {
    if (this.#state.phase !== 'open' || this.#socket?.readyState !== WebSocket.OPEN) return false;
    for (let from = 0; from < data.length; from += FRAME) this.#socket.send(data.slice(from, from + FRAME));
    return true;
  }

  resize({ cols, rows }: { cols: number; rows: number }): void { this.#say({ t: 'resize', cols, rows }); }

  stop(): void { this.#allowed = false; this.#drop(); }
}

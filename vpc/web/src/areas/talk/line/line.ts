import { canPeer, openPeer, type Peer } from '../../../core/net/peer.ts';
import { isVisible } from '../../../core/state/visible.ts';
import type { FromPc, Heard, ToPc } from '../types.ts';
import { Newer, Sender } from './wire.ts';

/** What the line needs of a WebSocket. */
export type Socket = Pick<WebSocket, 'send' | 'close' | 'readyState' | 'bufferedAmount' | 'addEventListener'>;

export type LineEvents = {
  message(message: FromPc): void;
  voice(packet: Uint8Array<ArrayBuffer>): void;
  rate(kbit: number): void;
  /** The socket ended with this code, or nothing came for 8 s (0). Once, and not when we closed it. */
  gone(code: number): void;
};

const OPEN = 1;
const WAITING = 4000;             // bytes: a line with more gets no voice until they are gone
const SILENT_MS = 8000;
const BEAT_MS = 1000;

/**
 * One socket of a conversation, and the direct line beside it (SPEC talk 5.2). In good times every packet goes over both and the first
 * copy counts. Numbers, `heard` and the weak state belong to this object: a new socket begins them anew.
 */
export class Line {
  #socket: Socket;
  #on: LineEvents;
  #newer = new Newer();
  #sender: Sender;
  #peer: Peer | null = null;
  #voice: RTCDataChannel | null = null;
  #heardAt = Date.now();
  #beat: number;
  #over = false;

  constructor(socket: Socket, on: LineEvents) {
    [this.#socket, this.#on] = [socket, on];
    this.#sender = new Sender(
      (message) => this.#socket.readyState === OPEN && this.#socket.bufferedAmount <= WAITING && (this.#socket.send(message), true),
      (message) => this.#voice?.readyState === 'open' && this.#voice.bufferedAmount <= WAITING && (this.#voice.send(message), true),
      (kbit) => on.rate(kbit),
    );
    // shortcut: the direct line is tried once for each socket; a network that changes breaks the socket too, and the new one tries again.
    socket.addEventListener('open', () => { if (canPeer() && !this.#over) this.#offer(); });
    socket.addEventListener('message', ({ data }) => {
      if (this.#over) return;
      if (typeof data === 'string') this.#heard(data);
      else if (data instanceof ArrayBuffer) this.#take(data, 'relay');
    });
    socket.addEventListener('close', ({ code }) => this.#end(code));
    this.#beat = window.setInterval(() => this.#tick(), BEAT_MS);
  }

  /** Words get lost on this side. */
  get weak(): boolean { return this.#sender.weak; }

  /** False when there is no open socket to say it on. */
  send(message: ToPc): boolean {
    if (this.#over || this.#socket.readyState !== OPEN) return false;
    this.#socket.send(JSON.stringify(message));
    return true;
  }

  /** Not numbered before there is a socket: the PC would count what never went as lost. */
  put(packet: Uint8Array): void {
    if (!this.#over && this.#socket.readyState === OPEN) this.#sender.put(packet);
  }

  /** After the app was away: what it did not hear then is no silence of the PC. */
  wake(): void { this.#heardAt = Date.now(); }

  close(): void {
    if (this.#over) return;
    this.#over = true;
    clearInterval(this.#beat);
    this.#peer?.close();
    this.#socket.close();
  }

  #end(code: number): void {
    if (this.#over) return;
    this.close();
    this.#on.gone(code);
  }

  #tick(): void {
    if (!isVisible()) this.wake();
    else if (Date.now() - this.#heardAt >= SILENT_MS) { this.#end(0); return; }
    this.send({ t: 'heard', ...this.#newer.heard() });
  }

  #heard(text: string): void {
    let message: FromPc;
    try { message = JSON.parse(text); } catch { return; }
    this.wake();
    if (message.t === 'rtc') { this.#peer?.hear(message); return; }
    if (message.t === 'error' && message.code === 'no_rtc') { this.#peer?.close(); this.#sender.directOpen = false; return; }
    if (message.t === 'heard') this.#sender.heard(message);
    this.#on.message(message);
  }

  #take(data: ArrayBuffer, via: Heard['via']): void {
    this.wake();
    for (const [, packet] of this.#newer.take(data, via)) this.#on.voice(packet);
  }

  #offer(): void {
    try {
      this.#peer = openPeer({
        signal: (fields) => { this.send({ t: 'rtc', ...fields }); },
        opened: () => { this.#sender.directOpen = true; },
        gone: () => { this.#sender.directOpen = false; },
      }, (connection) => {
        const voice = this.#voice = connection.createDataChannel('voice', { ordered: false, maxRetransmits: 0 });
        voice.binaryType = 'arraybuffer';
        voice.onmessage = ({ data }) => { if (!this.#over && data instanceof ArrayBuffer) this.#take(data, 'direct'); };
        return [voice];
      });
    } catch { /* a browser that forbids it: the socket carries the voice alone */ }
  }
}

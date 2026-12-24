import type { Hello, Message } from '../types/wire.ts';
import { VpcError } from './error.ts';

type Waiting = { type: string; resolve: (message: Message) => void; reject: (error: VpcError) => void; timer: number };

const ANSWER_MS = 10_000;

/** One WebSocket to `/ws/rpc`: the steps of the handshake one after the other, then everything to one listener. */
export class Wire {
  readonly openedAt = Date.now();
  readonly hello: Promise<Hello>;
  closed = false;
  #socket: WebSocket;
  #name: string;
  #early: Message[] = [];
  #waiting: Waiting | null = null;
  #listener: ((message: Message) => void) | null = null;
  #onClose: ((code: number) => void) | null = null;

  constructor(host: string, name: string) {
    this.#name = name;
    this.#socket = new WebSocket(`wss://${host}/ws/rpc`);
    this.#socket.onmessage = (event) => this.#receive(event.data);
    this.#socket.onclose = (event) => this.#ended(event.code);
    this.hello = this.expect('hello') as unknown as Promise<Hello>;
  }

  send(message: object | string): void {
    if (this.closed || this.#socket.readyState !== WebSocket.OPEN) throw this.#lost();
    this.#socket.send(typeof message === 'string' ? message : JSON.stringify(message));
  }

  /** The next message of this type. A refusal of the PC and the end of the connection reject it. */
  expect(type: string, ms = ANSWER_MS): Promise<Message> {
    return new Promise((resolve, reject) => {
      const early = this.#early.findIndex((message) => message.t === type || message.t === 'refused');
      if (early >= 0) {
        const [message] = this.#early.splice(early, 1);
        if (message.t === type) resolve(message); else reject(refusal(message));
        return;
      }
      if (this.closed) { reject(this.#lost()); return; }
      const timer = window.setTimeout(() => {
        this.#waiting = null;
        reject(new VpcError('timeout', `${this.#name} has not answered.`));
      }, ms);
      this.#waiting = { type, resolve, reject, timer };
    });
  }

  /** From now on every message goes to `listener`, also those that came in the meantime. */
  listen(listener: (message: Message) => void, onClose: (code: number) => void): void {
    this.#listener = listener;
    this.#onClose = onClose;
    this.#early.splice(0).forEach(listener);
    if (this.closed) onClose(1006);
  }

  /** Ends it without telling the listener. */
  close(): void {
    this.#listener = this.#onClose = null;
    this.#ended(1000);
    this.#socket.close();
  }

  #receive(data: unknown): void {
    let message: Message;
    try {
      message = JSON.parse(String(data));
    } catch {
      return;
    }
    const waiting = this.#waiting;
    if (waiting && (message.t === waiting.type || message.t === 'refused')) {
      this.#waiting = null;
      clearTimeout(waiting.timer);
      if (message.t === waiting.type) waiting.resolve(message); else waiting.reject(refusal(message));
    } else if (this.#listener) this.#listener(message);
    else this.#early.push(message);
  }

  #ended(code: number): void {
    if (this.closed) return;
    this.closed = true;
    const waiting = this.#waiting;
    this.#waiting = null;
    if (waiting) {
      clearTimeout(waiting.timer);
      waiting.reject(code === 4003 ? new VpcError('locked_out', `${this.#name} lets this device wait after wrong PINs.`) : this.#lost());
    }
    this.#onClose?.(code);
  }

  #lost(): VpcError {
    return new VpcError('offline', `The connection to ${this.#name} is gone.`);
  }
}

const refusal = (message: Message) =>
  new VpcError(message.code ?? 'refused', message.msg ?? 'The PC refused this device.', { ...message.extra, refused: true });

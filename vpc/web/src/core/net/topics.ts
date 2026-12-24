import type { TopicHandle, TopicState } from '../types/link.ts';
import type { VpcError } from './error.ts';

type Entry = {
  topic: string; args: object; state: TopicState; listeners: Set<() => void>;
  id: number | null; linger: number;
};
/** Sends `sub` or `unsub`; `sub` resolves when the PC took it. */
export type TopicWire = { sub: (topic: string, args: object, id: number) => Promise<unknown>; unsub: (id: number) => void; nextId: () => number };

const EMPTY: TopicState = { data: null, error: null, stale: true, at: null };
const LINGER_MS = 400;
const AGAIN_MS = 10_000;
const PASSES = new Set(['failed', 'timeout', 'busy']);
const KEEP = 60;

/**
 * The topics that somebody looks at (contracts 10.4). One subscription per topic and arguments, however many components show
 * it. The last values stay after it ends and are shown greyed until new ones come.
 */
export class Topics {
  #entries = new Map<string, Entry>();
  #wire: TopicWire | null = null;
  #hidden = false;

  use(topic: string, args: object = {}): TopicHandle {
    const key = `${topic} ${JSON.stringify(args)}`;
    let entry = this.#entries.get(key);
    if (!entry) {
      entry = { topic, args, state: EMPTY, listeners: new Set(), id: null, linger: 0 };
      this.#entries.set(key, entry);
      this.#tidy();
    }
    const found = entry;
    return {
      get: () => found.state,
      subscribe: (listener) => {
        clearTimeout(found.linger);
        found.listeners.add(listener);
        this.#start(found);
        return () => {
          found.listeners.delete(listener);
          if (!found.listeners.size) found.linger = window.setTimeout(() => this.#stop(found), LINGER_MS);
        };
      },
    };
  }

  /** The connection stands: everything that is on view is asked for anew. */
  connected(wire: TopicWire): void {
    this.#wire = wire;
    this.restart();
  }

  disconnected(): void {
    this.#wire = null;
    for (const entry of this.#entries.values()) {
      entry.id = null;
      this.#set(entry, { ...entry.state, stale: true });
    }
  }

  /** After an unlock or a lock the PC answers differently. */
  restart(): void {
    for (const entry of this.#entries.values()) {
      this.#stop(entry);
      this.#start(entry);
    }
  }

  hide(hidden: boolean): void {
    if (this.#hidden === hidden) return;
    this.#hidden = hidden;
    this.restart();
  }

  event(id: number, data: unknown): void {
    for (const entry of this.#entries.values()) {
      if (entry.id === id) this.#set(entry, { data, error: null, stale: false, at: Date.now() });
    }
  }

  /** A reading went wrong after the first one. The PC goes on reading: the subscription stays, and the next `ev` ends the error. */
  failed(id: number, error: VpcError): void {
    for (const entry of this.#entries.values()) if (entry.id === id) this.#set(entry, { ...entry.state, error, stale: true });
  }

  #start(entry: Entry): void {
    if (!this.#wire || this.#hidden || entry.id !== null || !entry.listeners.size) return;
    const id = entry.id = this.#wire.nextId();
    this.#wire.sub(entry.topic, entry.args, id).then(
      () => { if (entry.id === id && entry.state.error) this.#set(entry, { ...entry.state, error: null }); },
      (error: VpcError) => {
        if (entry.id !== id) return;
        entry.id = null;
        if (error.code === 'offline') return;
        this.#set(entry, { ...entry.state, error, stale: true });
        // What may pass by itself is asked again; what needs him, or will never work, is not.
        if (PASSES.has(error.code)) window.setTimeout(() => this.#start(entry), AGAIN_MS);
      },
    );
  }

  #stop(entry: Entry): void {
    if (entry.id === null) return;
    this.#wire?.unsub(entry.id);
    entry.id = null;
    this.#set(entry, { ...entry.state, stale: true });
  }

  #set(entry: Entry, state: TopicState): void {
    entry.state = state;
    entry.listeners.forEach((listener) => listener());
  }

  #tidy(): void {
    if (this.#entries.size <= KEEP) return;
    for (const [key, entry] of this.#entries) {
      if (entry.listeners.size || entry.id !== null) continue;
      this.#entries.delete(key);
      return;
    }
  }
}

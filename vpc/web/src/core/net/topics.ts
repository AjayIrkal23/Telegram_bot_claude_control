import type { TopicHandle, TopicState } from '../types/link.ts';
import type { VpcError } from './error.ts';

type Entry = {
  topic: string; args: object; state: TopicState; listeners: Set<() => void>;
  id: number | null; linger: number;
};
/** Sends `sub` or `unsub`; `sub` resolves when the PC took it. `saidLocked`: the PC says that it is locked, whatever the page takes it for. */
export type TopicWire = {
  sub: (topic: string, args: object, id: number) => Promise<unknown>; unsub: (id: number) => void; nextId: () => number; saidLocked?: () => void;
};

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
      get: () => (this.#entries.get(key) ?? found).state,
      subscribe: (listener) => {
        // `#tidy` may have dropped it while the handle was held: then it is put back, or its values would never arrive.
        const held = this.#entries.get(key) ?? found;
        this.#entries.set(key, held);
        clearTimeout(held.linger);
        held.listeners.add(listener);
        this.#start(held);
        return () => {
          held.listeners.delete(listener);
          if (!held.listeners.size) held.linger = window.setTimeout(() => this.#stop(held), LINGER_MS);
        };
      },
    };
  }

  /** The connection stands: everything that is on view is asked for anew. */
  connected(wire: TopicWire): void {
    this.#wire = wire;
    this.#again();
  }

  disconnected(): void {
    this.#wire = null;
    for (const entry of this.#entries.values()) {
      entry.id = null;
      this.#set(entry, { ...entry.state, stale: true });
    }
  }

  /** After an unlock or a lock the PC answers differently: what a page that he has left had read is not of this answer. */
  restart(): void {
    for (const entry of this.#entries.values()) if (!entry.listeners.size) entry.state = EMPTY;
    this.#again();
  }

  hide(hidden: boolean): void {
    if (this.#hidden === hidden) return;
    this.#hidden = hidden;
    this.#again();
  }

  #again(): void {
    for (const entry of this.#entries.values()) {
      this.#stop(entry);
      this.#start(entry);
    }
  }

  event(id: number, data: unknown): void {
    for (const entry of this.#entries.values()) {
      if (entry.id === id) this.#set(entry, { data, error: null, stale: false, at: Date.now() });
    }
  }

  /** A reading went wrong after the first one. The PC goes on reading: the subscription stays, and the next `ev` ends the error. */
  failed(id: number, error: VpcError): void {
    for (const entry of this.#entries.values()) if (entry.id === id) this.#refused(entry, error);
  }

  /** What a locked PC no longer says is not shown from memory: neither here nor on a page that he has left. */
  #refused(entry: Entry, error: VpcError): void {
    const locked = error.code === 'locked';
    if (locked) for (const other of this.#entries.values()) if (!other.listeners.size) other.state = EMPTY;
    this.#set(entry, { ...(locked ? EMPTY : entry.state), error, stale: true });
    if (locked) this.#wire?.saidLocked?.();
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
        this.#refused(entry, error);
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

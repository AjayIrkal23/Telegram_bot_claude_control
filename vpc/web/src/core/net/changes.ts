import type { Change, LiveChange } from '../types/wire.ts';

const OVER = new Set(['kept', 'reverted', 'failed', 'cancelled']);
const APPLIES_MS = 1500;     // the PC applies 1 s after its answer
const SILENCE_MS = 4000;
const RESENT_MS = 2000;

type Hooks = { changed: (list: LiveChange[]) => void; over: (change: Change) => void; reopen: () => void };

/**
 * The changes with a way back that a PC reports (contracts 11). A change of the network can be kept only over a socket that
 * was opened after it was applied: this class asks for such a socket as soon as it is needed.
 */
export class Changes {
  #list: LiveChange[] = [];
  #appliedAt = new Map<string, number>();
  #hooks: Hooks;
  #openedAt = 0;

  constructor(hooks: Hooks) {
    this.#hooks = hooks;
  }

  get list(): LiveChange[] { return this.#list; }

  /** Nothing more will be heard of them for now: after an unlock or a new session the PC names those that still hold. */
  hide(): void { this.#put([]); }

  /** A new session: the PC names again what still holds, and what it does not name is over. */
  connected(openedAt: number): void {
    this.#openedAt = openedAt;
    const old = new Set(this.#list);
    if (old.size) window.setTimeout(() => this.#put(this.#list.filter((change) => !old.has(change))), RESENT_MS);
  }

  receive(change: Change): void {
    const known = this.#list.find(({ id }) => id === change.id);
    const others = this.#list.filter(({ id }) => id !== change.id);
    if (OVER.has(change.state)) {
      this.#appliedAt.delete(change.id);
      this.#put(others);
      if (known || change.state !== 'cancelled') this.#hooks.over(change);
      return;
    }
    this.#put([...others, { ...change, endsAt: Date.now() + change.seconds_left * 1000 }]);
    if (change.net && change.kind === 'rev') this.#fresh(change);
  }

  #fresh(change: Change): void {
    if (change.state === 'applying') {
      if (this.#appliedAt.has(change.id)) return;
      this.#appliedAt.set(change.id, Date.now() + APPLIES_MS);
      // Cutting the link can also swallow the news that it was cut.
      window.setTimeout(() => { if (this.#list.some(({ id, state }) => id === change.id && state === 'applying')) this.#hooks.reopen(); }, SILENCE_MS);
      return;
    }
    const applied = Math.min(this.#appliedAt.get(change.id) ?? Infinity, Date.now());
    this.#appliedAt.set(change.id, applied);
    if (this.#openedAt < applied) this.#hooks.reopen();
  }

  #put(list: LiveChange[]): void {
    this.#list = list;
    this.#hooks.changed(list);
  }
}

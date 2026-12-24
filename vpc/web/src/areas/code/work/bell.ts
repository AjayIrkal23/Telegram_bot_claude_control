import { useSyncExternalStore } from 'react';

/** Says that something of an object has changed. The texts live outside of React, because they have to outlive the page. */
export class Bell {
  #rung = 0;
  #listeners = new Set<() => void>();
  ring(): void { this.#rung += 1; this.#listeners.forEach((listener) => listener()); }
  subscribe = (listener: () => void): (() => void) => { this.#listeners.add(listener); return () => { this.#listeners.delete(listener); }; };
  get = (): number => this.#rung;
}

export const useBell = (bell: Bell): number => useSyncExternalStore(bell.subscribe, bell.get);

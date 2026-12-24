import { useSyncExternalStore } from 'react';

/** A value that components read and anything may set. */
export type Store<T> = { get: () => T; set: (value: T | ((old: T) => T)) => void; use: () => T };

export function store<T>(first: T): Store<T> {
  let value = first;
  const listeners = new Set<() => void>();
  const get = () => value;
  const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
  return {
    get,
    set: (next) => {
      value = typeof next === 'function' ? (next as (old: T) => T)(value) : next;
      listeners.forEach((listener) => listener());
    },
    use: () => useSyncExternalStore(subscribe, get),
  };
}

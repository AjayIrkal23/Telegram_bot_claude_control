/**
 * What this device remembers, in the form of `localStorage` (contracts 29, line 17). A browser that is "Only for today"
 * keeps it in memory, so that nothing of him stays on a computer that is not his.
 */
let today: Map<string, string> | null = null;

/** From now on nothing that is remembered reaches the browser's own storage. */
export function keepForToday(): void {
  today ??= new Map();
}

/** For tests: as a page that was just loaded. */
export function keepAsUsual(): void {
  today = null;
}

/** A private window may refuse the storage: then reading finds nothing and writing is left out. */
function stored<T>(use: (storage: Storage) => T, otherwise: T): T {
  try {
    return use(window.localStorage);
  } catch {
    return otherwise;
  }
}

export const keep: Storage = {
  getItem: (key) => (today ? today.get(key) ?? null : stored((s) => s.getItem(key), null)),
  setItem: (key, value) => { if (today) today.set(key, String(value)); else stored((s) => s.setItem(key, value), undefined); },
  removeItem: (key) => { today?.delete(key); stored((s) => s.removeItem(key), undefined); },
  clear: () => { today?.clear(); if (!today) stored((s) => s.clear(), undefined); },
  key: (index) => (today ? [...today.keys()][index] ?? null : stored((s) => s.key(index), null)),
  get length() { return today ? today.size : stored((s) => s.length, 0); },
};

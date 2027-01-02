/** What the keys, the drafts and `net/follow.ts` use of IndexedDB, in memory. A request answers in the next turn, a change is complete after its requests. */
export function fakeDatabases() {
  const bases = new Map<string, Map<unknown, unknown>>();
  const asked = <T>(result: T, failed = false) => {
    const request = { result, error: null, onsuccess: null as null | (() => void), onerror: null as null | ((event: object) => void) };
    queueMicrotask(() => (failed ? request.onerror?.({ preventDefault() {} }) : request.onsuccess?.()));
    return request;
  };
  const store = (rows: Map<unknown, unknown>) => ({
    get: (key: unknown) => asked(rows.get(key)),
    getAllKeys: () => asked([...rows.keys()]),
    getAll: () => asked([...rows.values()]),
    put: (value: unknown, key: unknown) => asked(rows.set(key, value) && key),
    add: (value: unknown, key: unknown) => asked(key, rows.has(key) || !rows.set(key, value)),
    delete: (key: unknown) => asked(rows.delete(key)),
    clear: () => asked(rows.clear()),
  });
  return {
    deleteDatabase: (name: string) => bases.delete(name),
    /** One store to a database is all that these have. */
    open(name: string) {
      const fresh = !bases.has(name);
      if (fresh) bases.set(name, new Map());
      const db = {
        createObjectStore: () => {}, close: () => {}, onclose: null,
        transaction: () => {
          const change = { oncomplete: null as null | (() => void), onerror: null, onabort: null, error: null, objectStore: () => store(bases.get(name)!) };
          setTimeout(() => change.oncomplete?.(), 0);
          return change;
        },
      };
      const request = { result: db, error: null, onupgradeneeded: null as null | (() => void), onsuccess: null as null | (() => void), onerror: null };
      queueMicrotask(() => { if (fresh) request.onupgradeneeded?.(); request.onsuccess?.(); });
      return request;
    },
  };
}

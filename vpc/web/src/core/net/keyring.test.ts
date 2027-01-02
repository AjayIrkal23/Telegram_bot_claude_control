import { expect, test, vi } from 'vitest';
import { indexedDbStore } from './keyring.ts';

/** Only what the store uses of IndexedDB. A database that the browser closed takes no transaction any more. */
function fakeDatabases() {
  const opened: { closed: boolean; onclose: null | (() => void) }[] = [];
  const open = () => {
    const db = {
      closed: false,
      onclose: null as null | (() => void),
      transaction() {
        if (this.closed) throw new DOMException('The database connection is closing.', 'InvalidStateError');
        const tx: { oncomplete?: () => void; objectStore: () => object } = {
          objectStore: () => ({ get: () => { queueMicrotask(() => tx.oncomplete!()); return { result: 'kept' }; } }),
        };
        return tx;
      },
    };
    opened.push(db);
    const request: { result: unknown; onsuccess?: () => void } = { result: db };
    queueMicrotask(() => request.onsuccess!());
    return request;
  };
  return { opened, open };
}

test.each([true, false])('a database that the browser closed under the page is opened again (and said so: %s)', async (said) => {
  const fake = fakeDatabases();
  vi.stubGlobal('indexedDB', { open: fake.open });
  const store = indexedDbStore();
  expect(await store.get('device')).toBe('kept');
  fake.opened[0].closed = true;
  if (said) fake.opened[0].onclose?.();          // an iPhone that slept may leave a dead one without a word
  expect(await store.get('device')).toBe('kept');
  expect(fake.opened).toHaveLength(2);
  vi.unstubAllGlobals();
});

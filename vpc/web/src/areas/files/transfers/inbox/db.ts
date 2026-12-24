import type { Ref } from '../../types/files.ts';

/** A file that another app has shared (contracts 20.2): `sw.js` puts it here. `to`: where he wants it, so that it goes on after the app was closed. */
export type Shared = { id: string; at: number; name: string; type: string; file: File; to?: { pc: string; dir: Ref } };

async function change<T>(mode: IDBTransactionMode, work: (files: IDBObjectStore) => IDBRequest<T> | void): Promise<T | undefined> {
  const db = await new Promise<IDBDatabase>((done, fail) => {
    const open = indexedDB.open('vpc-share', 1);
    open.onupgradeneeded = () => open.result.createObjectStore('files', { keyPath: 'id' });
    open.onsuccess = () => done(open.result);
    open.onerror = () => fail(open.error);
  });
  try {
    return await new Promise((done, fail) => {
      const action = db.transaction('files', mode);
      const asked = work(action.objectStore('files'));
      action.oncomplete = () => done(asked ? asked.result : undefined);
      action.onerror = action.onabort = () => fail(action.error);
    });
  } finally { db.close(); }
}

/** The oldest first. A window that may not keep anything has none. */
export const sharedFiles = async (): Promise<Shared[]> =>
  ((await change('readonly', (files) => files.getAll()).catch(() => [])) as Shared[] ?? []).sort((a, b) => a.at - b.at);

export const keepTarget = (all: Shared[], to: Shared['to']): Promise<unknown> => change('readwrite', (files) => { all.forEach((one) => files.put({ ...one, to })); });
export const dropShared = (ids: string[]): Promise<unknown> => change('readwrite', (files) => { ids.forEach((id) => files.delete(id)); }).catch(() => {});

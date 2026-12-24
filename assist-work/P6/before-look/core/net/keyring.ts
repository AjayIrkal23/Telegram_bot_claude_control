import { makeDeviceKey } from '../lib/crypto.ts';
import type { Pc } from '../types/pc.ts';
import type { DeviceKey, Pairing } from '../types/wire.ts';

export interface KeyStore {
  get(key: string): Promise<any>;
  set(key: string, value: unknown): Promise<void>;
  delete(key: string): Promise<void>;
}

/** IndexedDB `vpc`, store `keys`: the only place where a browser keeps a key that no script can read out. */
export function indexedDbStore(): KeyStore {
  let opening: Promise<IDBDatabase> | null = null;
  const open = () => (opening ??= new Promise((resolve, reject) => {
    const request = indexedDB.open('vpc', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('keys');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => { opening = null; reject(request.error); };
  }));
  const run = async (mode: IDBTransactionMode, use: (store: IDBObjectStore) => IDBRequest) => {
    const tx = (await open()).transaction('keys', mode);
    const request = use(tx.objectStore('keys'));
    return new Promise<any>((resolve, reject) => {
      tx.oncomplete = () => resolve(request.result);
      tx.onerror = tx.onabort = () => reject(tx.error ?? request.error);
    });
  };
  return {
    get: (key) => run('readonly', (store) => store.get(key)),
    set: (key, value) => run('readwrite', (store) => store.put(value, key)),
    delete: (key) => run('readwrite', (store) => store.delete(key)),
  };
}

export function memoryStore(): KeyStore {
  const values = new Map<string, unknown>();
  return {
    get: async (key) => values.get(key),
    set: async (key, value) => void values.set(key, value),
    delete: async (key) => void values.delete(key),
  };
}

/**
 * The device key of this page (one for all PCs) and what each PC gave when it was paired. "Only for today" (`own: false`) uses
 * a key of its own that lies in memory only and is gone with the page.
 */
export class Keyring {
  #store: KeyStore;
  #today = new Map<string, Pairing>();
  #making: Promise<DeviceKey> | null = null;

  constructor(store: KeyStore) {
    this.#store = store;
  }

  /** The stored device key; made at the first use. Two PCs that ask at once get the same one. */
  deviceKey(): Promise<DeviceKey> {
    return (this.#making ??= (async () => {
      const known = await this.#store.get('device') as DeviceKey | undefined;
      if (known) return known;
      const key = await makeDeviceKey();
      await this.#store.set('device', key);
      return key;
    })().catch((error) => { this.#making = null; throw error; }));
  }

  async pairing(host: string): Promise<Pairing | null> {
    const today = this.#today.get(host);
    if (today) return today;
    const known = await this.#store.get(`pc:${host}`) as Omit<Pairing, 'key'> | undefined;
    return known ? { ...known, key: await this.deviceKey() } : null;
  }

  async keep(host: string, { key, ...rest }: Pairing): Promise<void> {
    if (!rest.own) {
      this.#today.set(host, { key, ...rest });
      return;
    }
    this.#today.delete(host);
    await this.#store.set(`pc:${host}`, rest);
    void navigator.storage?.persist?.().catch(() => {});   // else a browser may throw the key away when space runs short
  }

  /** The PC does not know this device any more: what was kept for it is worth nothing, and unsaved texts of its files must not stay here. */
  async forget({ host, name }: Pc): Promise<void> {
    this.#today.delete(host);
    try { indexedDB.deleteDatabase(`vpc-drafts-${name}`); } catch { /* a page without a database has no drafts */ }
    await this.#store.delete(`pc:${host}`);
  }
}

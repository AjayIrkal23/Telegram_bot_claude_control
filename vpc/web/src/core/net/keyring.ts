import { makeDeviceKey } from '../lib/crypto.ts';
import type { Pc } from '../types/pc.ts';
import type { DeviceKey, Pairing } from '../types/wire.ts';
import { moveKept } from './follow.ts';
import { forgetKept } from './forget.ts';
import { seenHosts } from './state.ts';

export interface KeyStore {
  get(key: string): Promise<any>;
  set(key: string, value: unknown): Promise<void>;
  delete(key: string): Promise<void>;
  keys(): Promise<string[]>;
}

/** IndexedDB `vpc`, store `keys`: the only place where a browser keeps a key that no script can read out. */
export function indexedDbStore(): KeyStore {
  let opening: Promise<IDBDatabase> | null = null;
  const open = () => (opening ??= new Promise((resolve, reject) => {
    const request = indexedDB.open('vpc', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('keys');
    request.onsuccess = () => {
      request.result.onclose = () => { opening = null; };      // a browser may close it under the page: then anew
      resolve(request.result);
    };
    request.onerror = () => { opening = null; reject(request.error); };
  }));
  const begin = async (mode: IDBTransactionMode) => {
    const db = await open();
    try {
      return db.transaction('keys', mode);
    } catch {                                     // closed without a word
      opening = null;
      return (await open()).transaction('keys', mode);
    }
  };
  const run = async (mode: IDBTransactionMode, use: (store: IDBObjectStore) => IDBRequest) => {
    const tx = await begin(mode);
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
    keys: () => run('readonly', (store) => store.getAllKeys()),
  };
}

export function memoryStore(): KeyStore {
  const values = new Map<string, unknown>();
  return {
    get: async (key) => values.get(key),
    set: async (key, value) => void values.set(key, value),
    delete: async (key) => void values.delete(key),
    keys: async () => [...values.keys()],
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

  #forToday: Promise<DeviceKey> | null = null;

  /** The key of "Only for today": in memory only, one for all PCs of this page, gone with it. */
  todayKey(): Promise<DeviceKey> {
    return (this.#forToday ??= makeDeviceKey());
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

  /**
   * The name under which this browser keeps things of the PC at that address: after another name (27.8) what is kept goes over.
   * `note` false only follows what is noted already, so a browser that is only for today never gets a note.
   */
  async follow(pc: Pc, note: boolean): Promise<void> {
    const key = `name:${pc.host}`;
    const before = await this.#store.get(key) as string | undefined;
    if (before === pc.name || (!before && !note)) return;
    if (before) await moveKept(before, pc);
    await this.#store.set(key, pc.name);
  }

  /** Every address that this browser keeps a key, a name or a last-seen time of, with the name noted for it ("": none). */
  async kept(): Promise<Map<string, string>> {
    const found = new Map([...seenHosts(), ...this.#today.keys()].map((host) => [host, '']));
    for (const key of await this.#store.keys()) {
      const [, what, host] = /^(pc|name):(.+)$/.exec(key) ?? [];
      if (host) found.set(host, what === 'name' ? String(await this.#store.get(key)) : found.get(host) ?? '');
    }
    return found;
  }

  /** The PC does not know this device any more: what was kept for it is worth nothing, and nothing of its files may stay here. */
  async forget(pc: Pc): Promise<void> {
    this.#today.delete(pc.host);
    forgetKept(pc);
    await this.#store.delete(`pc:${pc.host}`);
    await this.#store.delete(`name:${pc.host}`);
  }
}

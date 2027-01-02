/** Unsaved text on this device (ui-code.md 6): database `vpc-drafts-<pc>`, store `drafts`, key the path. `at` in seconds. */
export type Draft = { text: string; /** The version it began from. */ sha256: string; at: number };

export interface Drafts {
  /** Every one that is younger than 14 days; older ones go. */
  all(): Promise<Map<string, Draft>>;
  /** false: this browser keeps nothing. */
  put(path: string, draft: Draft): Promise<boolean>;
  /** Only while it is still this text: a second window may have written since. */
  drop(path: string, text: string): Promise<void>;
  clear(): Promise<void>;
}

const KEPT = 14 * 86_400;
const STORE = 'drafts';

const done = <T>(request: IDBRequest<T>): Promise<T> => new Promise((good, bad) => {
  request.onsuccess = () => good(request.result);
  request.onerror = () => bad(request.error);
});

export class DraftStore implements Drafts {
  #name: string;
  #open: Promise<IDBDatabase> | null = null;

  constructor(pc: string) { this.#name = `vpc-drafts-${pc}`; }

  #database(): Promise<IDBDatabase> {
    this.#open ??= new Promise<IDBDatabase>((good, bad) => {
      const request = indexedDB.open(this.#name, 1);
      request.onupgradeneeded = () => request.result.createObjectStore(STORE);
      request.onerror = () => bad(request.error);
      request.onsuccess = () => {
        const base = request.result;
        // The core deletes this database when the PC removes the device, and waits until nobody has it open.
        base.onversionchange = () => { base.close(); this.#open = null; };
        base.onclose = () => { this.#open = null; };
        good(base);
      };
    });
    this.#open.catch(() => { this.#open = null; });
    return this.#open;
  }

  /** Each step waits for the one before, so that a draft that was dropped does not come back. */
  #last: Promise<unknown> = Promise.resolve();
  #next<T>(work: (store: IDBObjectStore) => Promise<T>, mode: IDBTransactionMode, otherwise: T): Promise<T> {
    const mine = this.#last.then(async () => {
      const change = (await this.#database()).transaction(STORE, mode);
      const over = new Promise<void>((good, bad) => { change.oncomplete = () => good(); change.onabort = () => bad(change.error); });
      over.catch(() => {});                    // `work` has failed then too, and says so
      const answer = await work(change.objectStore(STORE));
      await over;
      return answer;
    }).catch(() => otherwise);
    this.#last = mine;
    return mine;
  }

  all(): Promise<Map<string, Draft>> {
    return this.#next(async (store) => {
      const [paths, drafts] = await Promise.all([done(store.getAllKeys()), done(store.getAll() as IDBRequest<Draft[]>)]);
      const oldest = Date.now() / 1000 - KEPT;
      const found = new Map(paths.map((path, i) => [String(path), drafts[i]]));
      for (const [path, draft] of found) if (!(draft?.at > oldest)) { store.delete(path); found.delete(path); }
      return found;
    }, 'readwrite', new Map());
  }

  put = (path: string, draft: Draft): Promise<boolean> => this.#next(async (store) => { await done(store.put(draft, path)); return true; }, 'readwrite', false);
  // Read and deleted in one transaction: another window cannot write in between.
  drop = (path: string, text: string): Promise<void> => this.#next<void>(async (store) => {
    if ((await done(store.get(path) as IDBRequest<Draft | undefined>))?.text === text) await done(store.delete(path));
  }, 'readwrite', undefined);
  clear = (): Promise<void> => this.#next<void>(async (store) => { await done(store.clear()); }, 'readwrite', undefined);
}

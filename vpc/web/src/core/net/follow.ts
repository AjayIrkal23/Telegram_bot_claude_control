/**
 * A PC that got another name (contracts 27.8) brings along what this browser keeps under the old one: every entry of ours that ends
 * in it, the records about several PCs, and the unsaved texts of the editor.
 */
import type { Pc } from '../types/pc.ts';
import { isOf } from './forget.ts';

export async function moveKept(old: string, pc: Pc): Promise<void> {
  [() => localStorage, () => sessionStorage].forEach((storage) => {
    try { moveEntries(storage(), old, pc.name); } catch { /* a page without storage keeps nothing */ }
  });
  await moveDrafts(old, pc.name).catch(() => {});             // no database, or an old one that stays where it is
}

function moveEntries(storage: Storage, from: string, to: string): void {
  for (const key of Object.keys(storage).filter((one) => one.startsWith('vpc'))) {
    const value = storage.getItem(key)!;
    const mine = isOf(key, { name: from, host: from } as Pc);
    const place = mine ? key.slice(0, -from.length) + to : key;
    let said = value;
    if (value.startsWith('{') || value.startsWith('[')) {
      try { said = JSON.stringify(renamed(JSON.parse(value), from, to)); } catch { /* not a record: as it is */ }
    }
    if (place === key) { if (said !== value) storage.setItem(key, said); continue; }
    if (storage.getItem(place) === null) storage.setItem(place, said);        // what stands under the new name already is newer
    storage.removeItem(key);
  }
}

/** The fields that say which PC is meant (`pc`, `from`, `to`), and the keys of a map by PC. */
function renamed(value: unknown, from: string, to: string): unknown {
  if (Array.isArray(value)) return value.map((one) => renamed(one, from, to));
  if (value === null || typeof value !== 'object') return value;
  // Only a map of lists has PCs as its keys. Elsewhere a key is the name of a field, and a PC may be called "pc".
  const byPc = Object.values(value).every(Array.isArray);
  return Object.fromEntries(Object.entries(value).map(([key, inside]) =>
    [byPc && key === from ? to : key, ['pc', 'from', 'to'].includes(key) && inside === from ? to : renamed(inside, from, to)]));
}

const STORE = 'drafts';
const done = <T>(request: IDBRequest<T>): Promise<T> => new Promise((good, bad) => {
  request.onsuccess = () => good(request.result);
  request.onerror = () => bad(request.error);
});

/** `vpc-drafts-<pc>`, as `areas/code/lib/drafts.ts` makes it: version 1, one store, the path as the key. */
function drafts(pc: string): Promise<IDBDatabase> {
  const request = indexedDB.open(`vpc-drafts-${pc}`, 1);
  request.onupgradeneeded = () => request.result.createObjectStore(STORE);
  return done(request);
}

async function moveDrafts(from: string, to: string): Promise<void> {
  const [old, next] = [await drafts(from), await drafts(to)];
  const read = old.transaction(STORE).objectStore(STORE);
  const [paths, texts] = await Promise.all([done(read.getAllKeys()), done(read.getAll())]);
  const write = next.transaction(STORE, 'readwrite');
  const over = new Promise<void>((good, bad) => { write.oncomplete = () => good(); write.onabort = () => bad(write.error); });
  // One that is there under the new name already is newer: it stays.
  paths.forEach((path, i) => { write.objectStore(STORE).add(texts[i], path).onerror = (event) => event.preventDefault(); });
  await over;
  old.close();
  next.close();
  indexedDB.deleteDatabase(`vpc-drafts-${from}`);
}

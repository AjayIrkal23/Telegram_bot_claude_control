import { getConfig } from '../state/app.ts';
import type { Pc } from '../types/pc.ts';

const CLOSING_MS = 1000;

/**
 * Deletes whatever this device keeps for one PC, without knowing what the areas keep: every entry and database of ours whose name ends in the name or
 * the address of the PC ("vpc-code:studio", "vpc.seen.pc.example.in", "vpc-drafts-studio"), and its part of a record about several PCs.
 */
export function forgetKept(pc: Pc): void {
  const clear = () => [() => localStorage, () => sessionStorage].forEach((storage) => {
    try { clearStorage(storage(), pc); } catch { /* a page without storage keeps nothing */ }
  });
  clear();
  window.setTimeout(clear, CLOSING_MS);                          // a page that is closing now may write once more
  void clearDatabases(pc);
}

/** How much of the end of this key is the name or the address of that PC. */
const share = (key: string, { name, host }: Pc): number =>
  Math.max(0, ...[name, host].filter((one) => [':', '.', '-'].some((before) => key.endsWith(before + one))).map((one) => one.length));

/** "vpc-drafts-office-pc" ends in "pc" too, and is of the PC "office-pc". */
export function isOf(key: string, pc: Pc): boolean {
  const mine = key.startsWith('vpc') ? share(key, pc) : 0;
  return mine > 0 && getConfig().pcs.every((other) => share(key, other) <= mine);
}

function clearStorage(storage: Storage, pc: Pc): void {
  for (const key of Object.keys(storage).filter((one) => one.startsWith('vpc'))) {
    if (isOf(key, pc)) { storage.removeItem(key); continue; }
    const text = storage.getItem(key)!;
    if (!text.startsWith('{') || !text.includes(`"${pc.name}"`)) continue;
    try { storage.setItem(key, JSON.stringify(without(JSON.parse(text), pc.name))); } catch { storage.removeItem(key); }
  }
}

/** `{pc: 'studio', folders: {studio: […], lab: […]}}` loses both of the first. */
function without(value: unknown, name: string): unknown {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return value;
  return Object.fromEntries(Object.entries(value).filter(([key, inside]) => key !== name && inside !== name).map(([key, inside]) => [key, without(inside, name)]));
}

async function clearDatabases(pc: Pc): Promise<void> {
  try {
    const known = await indexedDB.databases?.().catch(() => []) ?? [];                  // an older browser does not list them: then at least the drafts
    const names = known.flatMap(({ name }) => (name && isOf(name, pc) ? [name] : []));
    for (const name of new Set([`vpc-drafts-${pc.name}`, ...names])) indexedDB.deleteDatabase(name);
  } catch { /* a page without a database has none */ }
}

import type { TermRow } from '../types/term.ts';

/** Terminals that he opened a moment ago, and whether they are root's: the PC's list names them only up to two seconds later. */
const made = new Map<string, boolean>();

export const note = (id: string, root: boolean): void => { made.set(id, root); };
export const forget = (id: string): void => { made.delete(id); };

/** Whose terminal it is: true for root, null while nobody knows. A terminal that is in no list is over, and any answer does. */
export function rootOf(id: string, rows: TermRow[] | undefined | null): boolean | null {
  if (id.startsWith('c')) return false;
  return rows?.find((row) => row.id === id)?.root ?? made.get(id) ?? (rows ? false : null);
}

/** The list with the one in front, also when the list does not have it yet. */
export function withMade(rows: TermRow[], active: string | null): TermRow[] {
  rows.forEach(({ id }) => made.delete(id));
  const root = active ? made.get(active) : undefined;
  return active && root !== undefined
    ? [...rows, { id: active, title: '…', root, folder: '', command: '', created: 0, dead: false, status: null, viewers: 0 }] : rows;
}

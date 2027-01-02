/**
 * What a search field or a filter leaves of a list. The PC searches (agent/system/procs.py, services.py, journal.py); by the same rule the page
 * narrows what it still shows while the answer is on its way. `fits.cases.json` holds the cases that both sides are tested with.
 */
import type { JournalRow, ProcRow, ServiceRow } from './types.ts';

const holds = (q: string, ...texts: (string | number | undefined)[]): boolean => {
  const wanted = q.toLowerCase();
  return texts.some((text) => String(text ?? '').toLowerCase().includes(wanted));
};

export const programFits = (row: ProcRow, q: string): boolean => holds(q, row.name, row.user, row.pid, row.cmd);

/** `tree`: whoever started one that fits stays too, or the tree would lose its branches. */
export function programsThatFit(rows: ProcRow[], q: string, tree: boolean): ProcRow[] {
  if (!q) return rows;
  const kept = new Set(rows.filter((row) => programFits(row, q)));
  if (tree) {
    const known = new Map(rows.map((row) => [row.pid, row]));
    for (const row of kept) {                             // a set hands out what is added on the way too
      const parent = known.get(row.ppid);
      if (parent) kept.add(parent);
    }
  }
  return rows.filter((row) => kept.has(row));
}

/** "active" is the filter Running: a service that has done its work is active to systemd, and its row says "done". */
export const serviceFits = (row: ServiceRow, q: string, state = ''): boolean =>
  (!state || (row.active === state && !(state === 'active' && row.sub === 'exited'))) && holds(q, row.unit, row.desc);

const CUT = 2000;          // the PC cuts a message off here (agent/system/journal.py): what was searched for may stand behind it

/** `t` 0 is a word of the PC itself about its journal. */
export const lineFits = ({ t, msg }: JournalRow, q: string): boolean => t === 0 || msg.length >= CUT || holds(q, msg);

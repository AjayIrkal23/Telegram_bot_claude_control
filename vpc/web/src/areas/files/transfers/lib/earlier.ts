import type { Row } from '../types.ts';

export type Old = { pc: string; row: Row; there?: Row };
/** Rows that say the same: thirty photos into one folder are one line. */
export type Past = Old & { n: number; bytes: number };

const CLOSE = 600;                          // seconds between two that belong together
const over = ({ row }: Old): number => row.ended ?? row.started;

/** What is over, the newest first. Only what came through is put together: each failure stands for itself, with what can be done about it. */
export function pastOf(rows: Old[]): Past[] {
  const past: (Past & { last: number })[] = [];
  for (const one of rows.filter(({ row }) => row.state !== 'running').sort((a, b) => over(b) - over(a))) {
    const { pc, row } = one;
    const same = row.state === 'done' && !row.peer ? past.find((other) => other.pc === pc && other.row.state === 'done' && !other.row.peer && other.row.dir === row.dir && other.row.via === row.via
      && other.row.folder === row.folder && other.row.device === row.device && other.last - over(one) < CLOSE) : undefined;
    if (same) { same.n += 1; same.bytes += row.size ?? row.done; same.last = over(one); } else past.push({ ...one, n: 1, bytes: row.size ?? row.done, last: over(one) });
  }
  return past.map(({ last: _, ...one }) => one);
}

/** Where it came from and went to, in words; the folder follows. */
export function wayOf({ pc, row }: Old): string {
  const { dir, via, peer } = row;
  if (peer) return dir === 'down' ? `${pc} to ${peer}` : `${peer} to ${pc}`;
  if (via === 'chat') return dir === 'up' ? `from the chat to ${pc}` : `from ${pc} to the chat`;
  return dir === 'up' ? `to ${pc}` : `from ${pc}`;
}

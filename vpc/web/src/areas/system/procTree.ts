import type { ProcRow } from './types.ts';

export type Placed = { row: ProcRow; depth: number };
export type Sort = 'cpu' | 'mem' | 'name';

const ORDER: Record<Sort, (a: ProcRow, b: ProcRow) => number> = {
  cpu: (a, b) => b.cpu - a.cpu || b.rss - a.rss,
  mem: (a, b) => b.rss - a.rss,
  name: (a, b) => a.name.localeCompare(b.name),
};

/** Each program below the one that started it, siblings in the chosen order. */
export function asTree(rows: ProcRow[], sort: Sort): Placed[] {
  const known = new Set(rows.map((row) => row.pid));
  const children = new Map<number, ProcRow[]>();
  const top: ProcRow[] = [];
  for (const row of rows) {
    if (known.has(row.ppid) && row.ppid !== row.pid) children.set(row.ppid, [...(children.get(row.ppid) ?? []), row]);
    else top.push(row);
  }
  const out: Placed[] = [];
  const walk = (row: ProcRow, depth: number) => {
    out.push({ row, depth });
    children.get(row.pid)?.sort(ORDER[sort]).forEach((child) => walk(child, depth + 1));
  };
  top.sort(ORDER[sort]).forEach((row) => walk(row, 0));
  return out;
}

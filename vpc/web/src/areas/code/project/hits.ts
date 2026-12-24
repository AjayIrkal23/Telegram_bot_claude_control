import type { Hit } from '../types/code.ts';

/** The found places as they stand below each other: a file, then its lines. */
export type Line = { kind: 'file'; path: string; count: number } | { kind: 'hit'; hit: Hit };

export function linesOf(rows: Hit[]): Line[] {
  const files = new Map<string, Hit[]>();
  for (const row of rows) { if (!files.has(row.path)) files.set(row.path, []); files.get(row.path)!.push(row); }
  return [...files].flatMap(([path, hits]): Line[] => [{ kind: 'file', path, count: hits.length }, ...hits.map((hit): Line => ({ kind: 'hit', hit }))]);
}

/** The line in three pieces, so that the found one can be marked. What stands before it is cut at the left, so that the place itself is in view on the smallest phone. */
export function pieces({ text, col, len, at = col }: Hit): [string, string, string] {
  const before = text.slice(0, at).trimStart();
  return [before.length > 20 ? `…${before.slice(-16)}` : before, text.slice(at, at + len), text.slice(at + len)];
}

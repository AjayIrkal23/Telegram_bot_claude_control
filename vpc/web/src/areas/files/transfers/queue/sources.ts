import { keyOf } from '../../lib/refs.ts';
import type { Copy, Policy, Row, Source } from '../types.ts';
import { freeName, nextName } from './taken.ts';

/** What his answer to "is there already" means for one file. */
export function decideFor(file: Source, policy: Policy, all: Source[]): void {
  delete file.code;
  if (policy === 'both') file.as = freeName(nextName(file.as), new Set(all.filter((other) => other !== file && keyOf(other.dir) === keyOf(file.dir)).map(({ as }) => as)));
  else if (policy === 'replace') file.replace = true;
  else Object.assign(file, { there: true, kept: true });          // his word: it stays as it is over there
}

/** The PC says with one bit for each file which of them are there. Back comes what is over there of the others: of a large file that part stays, and the figure with it. */
export function take({ files, order, part = 0 }: Copy, row: Row | undefined, sent = part): number {
  const over = BigInt(`0x${row?.over || 0}`);
  const came = order.filter((index, n) => ((over >> BigInt(n)) & 1n) && !files[index].there).map((index) => files[index]);
  came.forEach((file) => { file.there = true; delete file.code; });
  return Math.max(0, sent - came.reduce((sum, { size }) => sum + size, 0));
}

import type { PcName } from '../types/pc.ts';

const STEP_MS = 6000;
/** Ten minutes. */
export const ROOM = 100;
/** Not seen for so long, the old part says nothing about now: the course begins anew. */
const GAP_MS = 30_000;

type Part = { step: number; sum: number; count: number };
type Kept = { at: number; parts: Part[] };
const kept = new Map<PcName, Kept>();

/** One reading of the processor. The PC keeps no history, so this page remembers what it has seen. */
export function noteCpu(pc: PcName, pct: number, now = Date.now()): void {
  let mine = kept.get(pc);
  if (!mine || now - mine.at > GAP_MS) kept.set(pc, mine = { at: now, parts: [] });
  mine.at = now;
  const step = Math.floor(now / STEP_MS);
  const last = mine.parts.at(-1);
  if (last?.step === step) { last.sum += pct; last.count += 1; } else mine.parts.push({ step, sum: pct, count: 1 });
  mine.parts = mine.parts.filter((part) => part.step > step - ROOM);
}

/** One value for every six seconds, the newest at the end. */
export function courseOf(pc: PcName): number[] {
  const parts = kept.get(pc)?.parts ?? [];
  const out: number[] = [];
  for (const [i, { step, sum, count }] of parts.entries()) {
    for (let empty = parts[i - 1]?.step ?? step; empty < step - 1; empty += 1) out.push(out.at(-1)!);
    out.push(sum / count);
  }
  return out.slice(-ROOM);
}

/** "last 10 minutes, highest 37 %" */
export function courseText(values: number[]): string {
  if (!values.length) return '';
  const minutes = Math.round((values.length * STEP_MS) / 60_000);
  return `${minutes < 1 ? '' : `last ${minutes === 1 ? 'minute' : `${minutes} minutes`}, `}highest ${Math.round(Math.max(...values))} %`;
}

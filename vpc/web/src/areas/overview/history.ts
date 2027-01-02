import { startTransition, useEffect, useState } from 'react';
import type { PcName } from '../../core/index.ts';
// Only Home and this page draw the ten minutes, so they are not in the core's index.
import { courseOf, noteCpu } from '../../core/pages/course.ts';
import type { Live } from '../system/types.ts';

const KEPT = 60;
/** Seconds. Not seen for so long, the old part says nothing about the last minute: it begins anew. */
const GAP = 10;

/** `at`: the moment for which the newest of the seconds stands. */
type Minute = { at: number; seconds: Live[] };
// Outside the pages, so that a page opened from another one goes on with what that one has seen.
const minutes = new Map<PcName, Minute>();

export function minuteOf(pc: PcName, now = Date.now()): Live[] {
  const mine = minutes.get(pc);
  return mine && now - mine.at <= GAP * 1000 ? mine.seconds : [];
}

/** One reading for each second. Readings come a little early or late: a second without one keeps the one before. */
export function noteLive(pc: PcName, live: Live, now = Date.now()): void {
  const mine = minutes.get(pc);
  const last = mine?.seconds.at(-1);
  if (last === live) return;
  const steps = mine ? Math.max(1, Math.round((now - mine.at) / 1000)) : Infinity;
  if (!mine || !last || steps > GAP) { minutes.set(pc, { at: now, seconds: [live] }); return; }
  // Never far ahead of the clock: after a weak line many readings come at once, and a break after them has still to be seen.
  const at = Math.min(mine.at + 1000 * steps, now + 500);
  minutes.set(pc, { at, seconds: [...mine.seconds, ...Array<Live>(steps - 1).fill(last), live].slice(-KEPT) });
}

/** The last minute of this PC, the newest at the end. Old (stale) readings add nothing. */
export function useMinute(pc: PcName, data: Live | null, stale: boolean): Live[] {
  const [seconds, setSeconds] = useState(() => minuteOf(pc));
  useEffect(() => {
    if (!data || stale) return;
    noteLive(pc, data);
    // A transition: many readings that come in one go would else be counted as an endless loop, and the page would fall away.
    startTransition(() => setSeconds(minuteOf(pc)));
    // A new reading is a new `data`; `stale` alone adds nothing.
  }, [pc, data]);
  return seconds;
}

/**
 * The ten minutes of the processor, one value for six seconds. `kept` is what the PC remembers itself (`slow.course`): it reaches
 * back to before the page was opened. What this page reads counts for Home too.
 */
export function useCourse(pc: PcName, data: Live | null, stale: boolean, kept: number[] = []): number[] {
  const [seen, setSeen] = useState(() => courseOf(pc));
  useEffect(() => {
    if (data && !stale) noteCpu(pc, data.cpu.pct);
    startTransition(() => setSeen(courseOf(pc)));                  // as above
    // As above.
  }, [pc, data]);
  return kept.length >= seen.length ? kept : seen;
}

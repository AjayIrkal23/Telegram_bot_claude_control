import { useState } from 'react';

const SECONDS: Record<string, number> = { second: 1, minute: 60, hour: 3600, day: 86_400, week: 604_800, month: 2_592_000, year: 31_536_000 };

/** How long a container has been up, from Docker's words ("Up 2 hours (healthy)", "Up Less than a second"); null while it is not. */
export function upFor(status: string): number | null {
  const found = /^Up (?:(Less than)|About|(\d+)) ?(?:an? )?([a-z]+?)s?\b/.exec(status);
  if (!found) return null;
  return found[1] ? 0 : Number(found[2] ?? 1) * (SECONDS[found[3]] ?? 0);
}

/**
 * How often a container was started while it is on view: it came up, or has been up for less time than a moment ago. Docker ends the
 * output of a container with its program, so whoever goes on reading after a start has to ask anew.
 */
export function useStarts(status: string | undefined): number {
  const [seen, setSeen] = useState<{ up: number | null | undefined; starts: number }>({ up: undefined, starts: 0 });
  const up = status === undefined ? seen.up : upFor(status);
  if (up !== seen.up) {
    const again = seen.up !== undefined && up !== null && up !== undefined && (seen.up === null || up < seen.up);
    setSeen({ up, starts: seen.starts + (again ? 1 : 0) });
  }
  return seen.starts;
}

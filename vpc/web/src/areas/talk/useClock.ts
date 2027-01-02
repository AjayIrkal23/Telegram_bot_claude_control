import { useEffect, useState } from 'react';
import { formatClock } from '../../core/lib/format.ts';

/** 2:13 since the line first opened (`since`, s); null before. It moves at the full second, so that two places never show different times. */
export function useClock(since: number | null): string | null {
  const [, draw] = useState(0);
  const passed = since === null ? 0 : Date.now() / 1000 - since;
  useEffect(() => {
    if (since === null) return undefined;
    const timer = window.setTimeout(() => draw((n) => n + 1), Math.ceil((1 - (passed - Math.floor(passed))) * 1000));
    return () => clearTimeout(timer);
  });
  return since === null ? null : formatClock(Math.floor(passed));
}

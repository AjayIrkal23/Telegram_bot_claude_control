import { useEffect, useRef, useState } from 'react';
import type { Batch } from './types.ts';

export type Line<T> = T | { skipped: number };
const MOST = 3000;

const added = <T,>(batch: Batch<T>): Line<T>[] => [...(batch.skipped ? [{ skipped: batch.skipped }] : []), ...batch.rows];

/**
 * The lines of a stream, batch after batch. A new question (`key`) starts empty, and so does a stream that was interrupted: its
 * first batch holds the last lines again. `oldest` is the place to read earlier lines from.
 */
export function useLines<T>(data: Batch<T> | null, stale: boolean, key: string) {
  const [lines, setLines] = useState<Line<T>[]>([]);
  const fresh = useRef(true);
  const seen = useRef<Batch<T> | null>(null);
  const [oldest, setOldest] = useState<string | null>(null);

  useEffect(() => {
    fresh.current = true;
    setLines([]);
    setOldest(null);
  }, [key]);

  useEffect(() => {
    if (stale) { fresh.current = true; return; }
    if (!data || data === seen.current) return;
    seen.current = data;
    const replace = fresh.current;
    fresh.current = false;
    setLines((old) => (replace ? added(data) : [...old, ...added(data)]).slice(-MOST));
    if (replace) setOldest(data.cursor ?? null);
  }, [data, stale, key]);

  const prepend = (batch: Batch<T>) => {
    setLines((old) => [...added(batch), ...old].slice(0, MOST));
    setOldest(batch.rows.length ? batch.cursor ?? null : null);
  };

  return { lines, oldest, prepend };
}

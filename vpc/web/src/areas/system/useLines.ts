import { startTransition, useEffect, useMemo, useRef, useState } from 'react';
import type { Batch } from './types.ts';

export type Line<T> = T | { skipped: number };
/** Lines kept while more come; once he has asked for earlier ones, four times as many, so that they do not go at once. */
const MOST = 3000;

type Chunk<T> = { lines: Line<T>[]; cursor: string | null };
/**
 * `oldest`: where earlier lines are read from. `back`: he has asked for some. `first`: the number of the line on top. Every line keeps
 * its number while others come or go above it, so that the list can stay where he reads; it counts anew in each `round`.
 */
type Held<T> = { chunks: Chunk<T>[]; oldest: string | null; back: boolean; first: number; round: number };

const empty = <T,>(round: number): Held<T> => ({ chunks: [], oldest: null, back: false, first: 0, round });
const chunk = <T,>({ rows, skipped, cursor }: Batch<T>): Chunk<T> => ({ lines: [...(skipped ? [{ skipped }] : []), ...rows], cursor: cursor ?? null });
const count = <T,>(chunks: Chunk<T>[]) => chunks.reduce((n, { lines }) => n + lines.length, 0);

/** A batch at the end. What is too much goes from the top, whole batches at a time, so that `oldest` stays a true place. */
function append<T>(old: Held<T>, batch: Batch<T>): Held<T> {
  let chunks = [...old.chunks, chunk(batch)];
  let oldest = count(old.chunks) ? old.oldest : batch.cursor ?? null;
  let first = old.first;
  while (chunks.length > 1 && count(chunks) > (old.back ? 4 * MOST : MOST)) {
    first += chunks[0].lines.length;
    chunks = chunks.slice(1);
    oldest = chunks.find((one) => one.cursor)?.cursor ?? null;
  }
  return { ...old, chunks, oldest, first };
}

/**
 * The lines of a stream, batch after batch. A new question (`key`) starts empty, and so does a stream that was interrupted: its
 * first batch holds the last lines again. `oldest` is the place to read earlier lines from.
 */
export function useLines<T>(data: Batch<T> | null, stale: boolean, key: string) {
  const [held, setHeld] = useState<Held<T>>(() => empty(0));
  const fresh = useRef(true);
  const seen = useRef<Batch<T> | null>(null);

  useEffect(() => {
    fresh.current = true;
    seen.current = null;              // a question asked again shortly after may answer with the very same batch
    setHeld((old) => empty(old.round + 1));
  }, [key]);

  useEffect(() => {
    if (stale) { fresh.current = true; return; }
    if (!data || data === seen.current) return;
    seen.current = data;
    const replace = fresh.current;
    fresh.current = false;
    // A transition: many batches that come in one go would else be counted as an endless loop, and lines would be lost.
    startTransition(() => setHeld((old) => append(replace ? empty<T>(old.round + 1) : old, data)));
  }, [data, stale, key]);

  const prepend = (batch: Batch<T>) => setHeld((old) => {
    const top = chunk(batch);
    // An empty page: nothing lies before it.
    return { ...old, chunks: [top, ...old.chunks], oldest: batch.rows.length ? top.cursor : null, back: true, first: old.first - top.lines.length };
  });

  const lines = useMemo(() => held.chunks.flatMap((one) => one.lines), [held.chunks]);
  return { lines, oldest: held.oldest, first: held.first, round: held.round, prepend };
}

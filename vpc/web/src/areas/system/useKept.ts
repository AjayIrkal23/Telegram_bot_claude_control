import { useState } from 'react';
import type { VpcError } from '../../core/index.ts';

/**
 * The last value, while the answer to the next question is still on its way: what is read again does not vanish for a moment.
 * What a locked PC no longer says does not stay (core/net/topics.ts).
 */
export function useKept<T>(value: T | null, error: VpcError | null): T | null {
  const [kept, setKept] = useState(value);
  const next = value ?? (error?.code === 'locked' ? null : kept);
  if (next !== kept) setKept(next);
  return next;
}

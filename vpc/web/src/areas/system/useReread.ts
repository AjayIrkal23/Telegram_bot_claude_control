import { useCallback, useState } from 'react';
import { usePc, useTopic } from '../../core/index.ts';
import { useKept } from './useKept.ts';

/** How often each topic of a PC was asked for. It goes on counting when he comes back to the page: a number used twice would show the values of then. */
const turns = new Map<string, number>();

/**
 * For a topic that the PC reads once: `reload` asks for it again. Other arguments start empty, so the last values stay on view
 * (greyed) until the new ones come; else the page falls back to its skeleton and an open sheet closes.
 */
export function useReread<T>(topic: string) {
  const key = `${topic} of ${usePc().name}`;
  const [turn, setTurn] = useState(() => turns.get(key) ?? 0);
  const now = useTopic<T>(topic, { turn });
  const data = useKept(now.data, now.error);
  const reload = useCallback(() => {
    const next = (turns.get(key) ?? 0) + 1;
    turns.set(key, next);
    setTurn(next);
  }, [key]);
  return { data, error: now.error, stale: now.stale, reload };
}

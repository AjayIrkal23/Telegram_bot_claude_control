import { findLink } from '../lib/core.ts';
import type { Row } from '../types.ts';

/** The list of a PC, also when no page shows it: called with what is there and at every change, never with old values. */
export function followRows(pc: string, tell: (rows: Row[]) => void): () => void {
  const topic = findLink(pc)?.topic('transfers');
  if (!topic) return () => {};
  let over = false;
  const look = () => {
    const { data, stale } = topic.get();
    if (!over && !stale && data) tell((data as { rows: Row[] }).rows);
  };
  const end = topic.subscribe(look);
  // After this function has returned: whoever is called may want to end it at once.
  queueMicrotask(look);
  return () => { over = true; end(); };
}

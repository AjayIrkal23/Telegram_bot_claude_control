import type { Protect } from './types.ts';

export type Guard = { level: 'free' | 'danger' | 'refuse'; why: string };

/**
 * What a button for `op` may do. `danger` goes through the held, protected action; where a service has none (a user's own),
 * it is as good as refused. The PC decides again when it is tapped.
 */
export function guardOf(protect: Protect | undefined, op: string, hasProtected = true): Guard {
  const found = protect?.[op];
  if (!found) return { level: 'free', why: '' };
  return { level: found[0] === 'danger' && hasProtected ? 'danger' : 'refuse', why: found[1] };
}

/** The reasons of the refused ones, each once. */
export const reasons = (guards: Guard[]): string[] =>
  [...new Set(guards.filter((guard) => guard.level !== 'free').map((guard) => guard.why))];

import { useSession } from '../../core/index.ts';
import type { Protect } from './types.ts';

/** A button is drawn only when the PC has its action (contracts 24): what its system does not have is not there. */
export function useHas(): (id: string) => boolean {
  const { actions } = useSession();
  return (id) => actions.has(id);
}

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

/** Each reason once, with the operations that it stands against: "Stop, Disable, Mask" has another than "Restart". */
export function reasons(guards: (Guard & { op: string })[]): { why: string; ops: string[] }[] {
  const found = new Map<string, string[]>();
  for (const { level, why, op } of guards) if (level !== 'free') found.set(why, [...(found.get(why) ?? []), op]);
  return [...found].map(([why, ops]) => ({ why, ops }));
}

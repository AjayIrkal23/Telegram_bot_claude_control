import { useAllStates } from '../lib/core.ts';

/** The PCs that answer and want their PIN. */
export function useLocked(): ReadonlySet<string> {
  return new Set([...useAllStates()].filter(([, { state, unlocked }]) => !unlocked && (state === 'ready' || state === 'locked')).map(([name]) => name));
}

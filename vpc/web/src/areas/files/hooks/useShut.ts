import { useSession } from '../../../core/index.ts';

/** The PC answers and waits for the unlock: nothing of its disk can be asked for now, and nothing that was seen stays. */
export function useShut(): boolean {
  const { unlocked, state } = useSession();
  return !unlocked && (state === 'ready' || state === 'locked');
}

/** The PC does not answer: what was read before stays, greyed, and nothing is offered that needs it. */
export function useAway(): boolean {
  return useSession().state === 'offline';
}

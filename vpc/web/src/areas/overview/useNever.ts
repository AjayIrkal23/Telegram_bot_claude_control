import { useRef } from 'react';
import { useLinkState } from '../../core/index.ts';

/**
 * The PC has not answered since this page was opened. The rows of the settings belong to their page, so there are no old ones then:
 * nothing to call old, and no bars that something would fill.
 */
export function useNever(): boolean {
  const { state } = useLinkState();
  const reached = useRef(false);
  if (state === 'ready' || state === 'locked') reached.current = true;
  return state === 'offline' && !reached.current;
}

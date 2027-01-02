/** What this area takes from behind `core/index.ts` and from the terminal, and where its own pages stand. In one place. */
import { useState } from 'react';
import { getAreas, go } from '../../../core/index.ts';
import { asking, newest } from '../../../core/state/overlays.ts';

/** Whether a question that opened since this part came on view waits for his answer, as the kit's buttons see it. */
export function useQuestion(): boolean {
  const [before] = useState(newest);
  return asking.use().some((id) => id > before);
}

export { useNow } from '../../../core/state/hooks.ts';
export { store } from '../../../core/state/store.ts';
export { asVpcError } from '../../../core/net/error.ts';
export { copyText } from '../../terminal/lib/copy.ts';

/** Whether this app has the editor (package P20) or the terminals: without them there is no button to them. */
export const hasArea = (id: 'code' | 'terminal'): boolean => getAreas().some((area) => area.id === id);

/** One word for each page, so that the way back from any of them is the list. */
export type Place = `project:${string}` | `session:${string}` | 'claude' | 'github';
export const placeOf = (pc: string, place?: Place): string[] => [pc, 'settings', 'claude', ...(place ? [place] : [])];
export const show = (pc: string, place?: Place): void => go(placeOf(pc, place));

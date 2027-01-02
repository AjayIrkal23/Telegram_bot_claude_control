import { useEffect } from 'react';
import { holdSwipes } from '../telegram/guards.ts';

/** On the live screen, in a terminal and in the editor, which has one beside it, a finger that drags must not close the app. */
export function useTelegram(path: string[]): void {
  const drags = path[1] === 'screen' || path[1] === 'terminal' || path[2] === 'code';
  useEffect(() => (drags ? holdSwipes() : undefined), [drags]);
}

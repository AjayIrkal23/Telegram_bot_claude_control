import { useEffect } from 'react';
import { holdSwipes } from '../telegram/guards.ts';

/** On the live screen and in a terminal a finger that drags must not close the app. */
export function useTelegram(path: string[]): void {
  const drags = path[1] === 'screen' || path[1] === 'terminal';
  useEffect(() => (drags ? holdSwipes() : undefined), [drags]);
}

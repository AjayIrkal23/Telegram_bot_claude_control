import { useCallback } from 'react';
import { VpcError } from '../net/error.ts';
import { useLink } from '../state/hooks.ts';
import type { PcName } from '../types/pc.ts';
import { runAct, type ActOpts } from './runAct.tsx';

export type Act = (id: string, args?: object, opts?: ActOpts) => Promise<any>;

/**
 * Runs an action of the registry: asks as `ask` and `ask_if` say, unlocks and proves where it has to, signs what vpc-root runs,
 * offers the protected action on `need_danger`, and resolves with the answer (a job: `{job}`; a sealed answer: what was in it).
 *
 * It shows the `after` text, and what went wrong, by itself, and throws a `VpcError` all the same, so that the page can go back
 * to what it showed (`cancelled`: he said no). `quiet` leaves both to the page: for queries whose answer or error it draws.
 */
export function useAct(pc?: PcName): Act {
  const link = useLink(pc);
  return useCallback((id, args, opts) => (link ? runAct(link, id, args, opts)
    : Promise.reject(new VpcError('offline', 'This page does not reach that PC.'))), [link]);
}

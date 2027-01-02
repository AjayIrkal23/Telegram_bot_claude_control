import { useRef } from 'react';
import { undo } from '../act/changeActs.ts';
import { asVpcError } from '../net/error.ts';
import { getLinks } from '../state/app.ts';
import { useAllStates, useNow } from '../state/hooks.ts';
import { toast } from '../state/overlays.ts';
import type { Link } from '../types/link.ts';
import type { PcName } from '../types/pc.ts';
import type { LiveChange } from '../types/wire.ts';

/**
 * A restart that is counting down when a browser is locked still comes, and from then on that browser hears nothing of it
 * (net/calls.ts). It is remembered here until its time, so that the way back stays on view. After an unlock the PC says what holds.
 * shortcut: a page loaded anew while locked has forgotten it; the PC would have to tell a locked browser what counts down.
 */
export function useComing(): { link: Link; change: LiveChange }[] {
  const states = useAllStates();
  const seen = useRef(new Map<PcName, LiveChange[]>());
  const coming = getLinks().flatMap((link) => {
    const { state, unlocked, changes } = states.get(link.pc.name)!;
    if (unlocked) seen.current.set(link.pc.name, changes.filter(({ kind }) => kind === 'count'));
    if (unlocked || state === 'unpaired') return [];
    return (seen.current.get(link.pc.name) ?? []).filter((one) => one.endsAt > Date.now() && !changes.some(({ id }) => id === one.id)).map((change) => ({ link, change }));
  });
  useNow(coming.length > 0);          // its seconds run, and at its time it goes
  return coming;
}

/** "Cancel": a locked PC asks for the unlock first, as from the bar of act/ChangeBar.tsx. */
export function cancelComing(link: Link, change: LiveChange): void {
  undo(link, change).catch((error) => {
    const { code, msg } = asVpcError(error);
    if (code !== 'cancelled') toast(msg || 'That did not work.', 'warn', link.pc.name);
  });
}

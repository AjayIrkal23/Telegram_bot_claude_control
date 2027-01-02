import type { VpcError } from '../net/error.ts';

/**
 * What to say of a first PIN that was surely not set: these answers come before the PC stores anything. `again`: the same
 * PIN can simply be sent once more; after a refusal it would only be refused again. Null for every other answer, after
 * which the PIN may be set.
 */
export function notSet(pc: string, { code, msg }: VpcError): { says: string; again: boolean } | null {
  if (code === 'busy') return { says: `${pc} is busy, so no PIN was set. Tap Set PIN to try again.`, again: true };
  if (code === 'need_phone') return { says: `No PIN was set on ${pc}. Confirm this browser on your phone, then tap Set PIN.`, again: true };
  if (code === 'refused') return { says: `No PIN was set on ${pc}. ${msg || `${pc} refused it.`}`, again: false };
  return null;
}

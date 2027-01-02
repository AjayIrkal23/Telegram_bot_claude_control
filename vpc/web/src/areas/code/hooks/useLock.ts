import { useEffect, useRef, useState } from 'react';
import { requestUnlock, useLink, useLinkState } from '../../../core/index.ts';
import { forgetDesk, openDesk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';

type Link = NonNullable<ReturnType<typeof useLink>>;

/** He has locked it himself, or the PC wants nobody in any more. */
const MEANT = new Set(['lock_all', 'revoked', 'off']);

/** Asks for the unlock. True as soon as the PC is unlocked: the sheet may stay open after that, to offer a passkey, and nothing needs to wait for it. */
export function unlockNow(link: Link): Promise<boolean> {
  return new Promise((done) => {
    const end = link.subscribe(() => { if (link.get().unlocked) { end(); done(true); } });
    void requestUnlock(link).then((unlocked) => { end(); done(unlocked); });
  });
}

/** The refusals on which the core deletes what it keeps of a PC. Another one (a door that was closed, a device that is locked out) waits for him. */
const GONE = new Set(['unknown_device', 'revoked']);
const watched = new WeakSet<Link>();
/** Taken off the list of this PC, wherever he is in the app then: the core deletes the drafts, and here nothing of its files stays either. */
function watchRemoval(link: Link): void {
  if (watched.has(link)) return;
  watched.add(link);
  link.subscribe(() => {
    const { state, refusal } = link.get();
    if (state === 'unpaired' && (!refusal || GONE.has(refusal.code))) forgetDesk(link.pc.name);      // no refusal: this device has no key for it
  });
}

/**
 * The text that stays on the screen when the lock comes in the middle of his work, or null. It is one that was there, that he has not saved, and of which a draft may be
 * kept: so none with a secret, none of root, and none in a browser that is his for today only. After a lock that is meant, nothing stays.
 */
export function useHeld(pc: string): OpenFile | null {
  const link = useLink();
  const { unlocked } = useLinkState();
  const [, draw] = useState(0);
  const now = useRef({ open: false, meant: false, file: null as OpenFile | null });
  if (unlocked) now.current = { open: true, meant: false, file: null };
  else if (now.current.open) {
    const desk = openDesk(pc);
    now.current.open = false;
    now.current.file = [desk?.current, desk?.active, desk?.second].find((file) => file?.phase === 'open' && desk!.drafts.may(file) === 'kept') ?? null;
  }
  useEffect(() => {
    if (!link) return undefined;
    watchRemoval(link);
    return link.on((event) => { if (event.type === 'locked') { now.current.meant = MEANT.has(event.reason); draw((n) => n + 1); } });
  }, [link]);
  useEffect(() => { if (!unlocked) { openDesk(pc)?.drafts.now(); openDesk(pc)?.write(); } }, [pc, unlocked]);
  return now.current.meant ? null : now.current.file;
}

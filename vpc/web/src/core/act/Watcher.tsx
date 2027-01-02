import { useEffect } from 'react';
import { getLinks } from '../state/app.ts';
import { useAllStates } from '../state/hooks.ts';
import { currentPath } from '../state/nav.ts';
import { toast } from '../state/overlays.ts';
import { dropPicture } from '../state/picture.ts';
import { isVisible } from '../state/visible.ts';
import { haptic } from '../telegram/haptic.ts';
import type { Link, LinkEvent } from '../types/link.ts';
import { AskSheet } from './AskSheet.tsx';
import { requestUnlock } from './unlock.tsx';
import { welcome } from './Welcome.tsx';

/** Searches and sizes draw their rows on their own page. */
const PAGE_JOB = /\.(search|du)$/;

function tell(link: Link, event: LinkEvent): void {
  const { name } = link.pc;
  switch (event.type) {
    case 'toast': toast(event.text, event.kind, name); break;
    case 'change': {
      const { state, what, msg, kind } = event.change;
      if (state === 'kept') { haptic('success'); toast(`Kept: ${what}`, 'info', name); }
      else if (state === 'reverted' && kind === 'timed') toast(`Over: ${what}`, 'info', name);        // it was meant to end by itself
      else if (state === 'reverted') { haptic('warning'); toast('Went back, nothing changed', 'info', name); }
      else if (state === 'cancelled') toast('Cancelled', 'info', name);
      else toast(msg || `${what} did not work`, 'warn', name);
      break;
    }
    case 'job': {
      const { state, title, line, kind } = event.job;
      if (state === 'running' || PAGE_JOB.test(kind)) break;
      if (state === 'failed') { haptic('error'); toast(`${title}: ${line || 'did not work'}`, 'warn', name); }
      else toast(state === 'done' ? `${title}: finished` : `${title}: stopped`, 'info', name);
      break;
    }
    case 'connected': void welcome(link, event.own); break;
    case 'locked':
      // Over the page that he looks at; on Home the card says it.
      if (isVisible() && currentPath()[0] === name && currentPath()[1] !== 'connect') void requestUnlock(link, 'locked');
      break;
  }
}

/** Shows what the PCs send without being asked. */
export function Watcher() {
  const states = useAllStates();
  useEffect(() => {
    const ends = getLinks().flatMap((link) => [
      link.on((event) => tell(link, event)),
      link.subscribe(() => { if (!link.get().unlocked) dropPicture(link.pc.name); }),
    ]);
    return () => ends.forEach((end) => end());
  }, []);
  return (
    <>
      {getLinks().map((link) => {
        const ask = states.get(link.pc.name)?.ask;
        return ask ? <AskSheet key={ask.id} link={link} ask={ask} /> : null;
      })}
    </>
  );
}

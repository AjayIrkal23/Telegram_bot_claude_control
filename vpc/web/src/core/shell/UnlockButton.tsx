import { requestUnlock } from '../act/unlock.tsx';
import { useLinkState } from '../state/hooks.ts';
import type { Link } from '../types/link.ts';
import css from './header.module.css';

/** Stands in the line at the top only while the PC answers and is locked. It looks smaller than it is: a finger has the whole height of the line. */
export function UnlockButton({ link }: { link: Link }) {
  const { state, unlocked } = useLinkState(link.pc.name);
  if (unlocked || (state !== 'ready' && state !== 'locked')) return null;
  const { name } = link.pc;
  return <button type="button" className={css.unlock} data-unlock aria-label={`Unlock ${name}`} onClick={() => { void requestUnlock(link); }}><span>Unlock<span> {name}</span></span></button>;
}

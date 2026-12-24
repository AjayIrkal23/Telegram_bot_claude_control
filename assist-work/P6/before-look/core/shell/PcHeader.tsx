import { IconLock, IconLockOpen } from '@tabler/icons-react';
import { requestUnlock } from '../act/unlock.tsx';
import { useAct } from '../act/useAct.ts';
import { PcBadge } from '../kit/PcBadge.tsx';
import { useBusy } from '../kit/useBusy.ts';
import { formatDuration, formatTime } from '../lib/format.ts';
import { findLink, getLinks } from '../state/app.ts';
import { useLinkState, useNow } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { useSize } from '../state/size.ts';
import { haptic } from '../telegram/haptic.ts';
import type { Link, LinkState } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import css from './header.module.css';

const unlockedFor = (state: LinkState, now: number): string => {
  const left = (state.unlockedUntil ?? 0) - now / 1000;
  return left > 0 ? formatDuration(Math.max(60, left)) : '';
};

/** "unlocked 27 min": how long it stays so. The PC decides; when the time shown is over and it says nothing, only "unlocked". */
export function lockText(state: LinkState, now: number): string {
  if (state.state === 'connecting') return 'connecting';
  if (state.state === 'offline') return state.lastSeen ? `offline since ${formatTime((state.offlineSince ?? state.lastSeen) / 1000)}` : 'offline';
  if (state.state === 'unpaired') return 'not connected';
  return state.unlocked ? `unlocked ${unlockedFor(state, now)}`.trim() : 'locked';
}

/** Which PC this is, on every page: mark, name, place, lock, and one tap to the same page of the other. */
export function PcHeader({ pc, path }: { pc: Pc; path: string[] }) {
  const state = useLinkState(pc.name);
  const size = useSize();
  const link = findLink(pc.name);
  const others = getLinks().filter((other) => other.pc.name !== pc.name);
  const open = state.state === 'ready' || state.state === 'locked';
  return (
    <header className={css.header}>
      <PcBadge pc={pc} size={36} />
      <div className={css.names}>
        <p className={css.name}>{pc.name}</p>
        <p className={css.where} data-cut>{pc.place}{!open && ` · ${lockText(state, 0)}`}</p>
      </div>
      {open && link && <LockChip link={link} short={size === 'phone'} />}
      {size === 'phone' && others.map((other) => (
        <button key={other.pc.name} type="button" className={css.switch} aria-label={`Switch to ${other.pc.name}`} title={`Switch to ${other.pc.name}`}
          onClick={() => { haptic('selection'); go([other.pc.name, ...path]); }}>
          <PcBadge pc={other.pc} size={30} />
        </button>
      ))}
    </header>
  );
}

/** The state of the lock and its switch in one: a tap locks at once, or opens the unlock sheet. */
function LockChip({ link, short }: { link: Link; short: boolean }) {
  const { name } = link.pc;
  const state = useLinkState(name);
  const now = useNow(state.unlocked, 15_000);
  const act = useAct(name);
  const [busy, run] = useBusy();
  const says = lockText(state, now);
  return state.unlocked ? (
    <button type="button" className={css.chip} aria-label={`${says}. Lock ${name}`} title={`Lock ${name}`} aria-busy={busy || undefined}
      onClick={() => { if (!busy) void run(() => act('auth.lock')); }}>
      <IconLockOpen size={18} stroke={1.8} aria-hidden="true" />{short ? unlockedFor(state, now) : says}
    </button>
  ) : (
    <button type="button" className={css.chip} data-locked onClick={() => { void requestUnlock(link); }} aria-label={`Unlock ${name}`}>
      <IconLock size={18} stroke={1.8} aria-hidden="true" />Unlock
    </button>
  );
}

import { IconSearch } from '@tabler/icons-react';
import { Button } from '../kit/Button.tsx';
import { PcBadge } from '../kit/PcBadge.tsx';
import { openSearch } from '../search/open.ts';
import { findLink, getLinks } from '../state/app.ts';
import { useLinkState } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { haptic } from '../telegram/haptic.ts';
import type { Pc } from '../types/pc.ts';
import css from './header.module.css';
import { tabsOf } from './tabs.tsx';
import { UnlockButton } from './UnlockButton.tsx';

/** The line at the top of a phone: which PC and which part of it, the search, and one tap to the same part of the other. A page with a title brings its own (kit/Screen.tsx). */
export function PcHeader({ pc, path }: { pc: Pc; path: string[] }) {
  const link = findLink(pc.name);
  const state = useLinkState(pc.name);
  const part = tabsOf(pc, state).find(({ id }) => id === path[0] && id !== 'overview');
  return (
    <header className={css.header}>
      <PcBadge pc={pc} size={24} />
      <p className={css.name}>{part ? <><span className="vh">{pc.name}, </span>{part.title}</> : pc.name}</p>
      {link && <UnlockButton link={link} />}
      <Button kind="plain" icon={IconSearch} label="Search everything" onClick={openSearch} />
      {getLinks().filter((other) => other.pc.name !== pc.name).map((other) => (
        <button key={other.pc.name} type="button" className={css.switch} aria-label={`Switch to ${other.pc.name}`} title={`Switch to ${other.pc.name}`}
          onClick={() => { haptic('selection'); go([other.pc.name, ...path]); }}>
          <PcBadge pc={other.pc} size={24} />
        </button>
      ))}
    </header>
  );
}

import { IconSearch } from '@tabler/icons-react';
import { PcScope } from '../kit/PcBadge.tsx';
import { openSearch } from '../search/open.ts';
import { useLinkState } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { haptic } from '../telegram/haptic.ts';
import type { Pc } from '../types/pc.ts';
import css from './shell.module.css';
import { tabsOf } from './tabs.tsx';

/** The five parts of a PC, at the thumb. */
export function TabBar({ pc, path }: { pc: Pc; path: string[] }) {
  const state = useLinkState(pc.name);
  return (
    <PcScope pc={pc}>
      <nav className={css.tabs} aria-label={`Parts of ${pc.name}`}>
        {tabsOf(pc, state).map(({ id, title }) => (
          <button key={id} type="button" aria-current={path[1] === id ? 'page' : undefined} onClick={() => { haptic('selection'); go([pc.name, id]); }}>{title}</button>
        ))}
      </nav>
    </PcScope>
  );
}

/** On Home the search takes that place. */
export const SearchBar = () => (
  <button type="button" className={css.find} onClick={openSearch}><IconSearch size={20} stroke={1.6} aria-hidden="true" />Search</button>
);

import { IconSearch } from '@tabler/icons-react';
import { PcScope } from '../kit/PcBadge.tsx';
import { openSearch, searchName } from '../search/open.ts';
import { useLinkState } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { haptic } from '../telegram/haptic.ts';
import type { Pc } from '../types/pc.ts';
import css from './shell.module.css';
import { tabsOf } from './tabs.tsx';

/** At the thumb: the five tabs of a PC and the search beside them. On Home the search alone. */
export function TabBar({ pc, path }: { pc: Pc | null; path: string[] }) {
  const state = useLinkState(pc?.name);
  if (!pc) {
    return (
      <div className={css.dock}>
        <button type="button" className={css.searchPill} onClick={openSearch}>
          <IconSearch size={20} stroke={1.8} aria-hidden="true" />{searchName()}
        </button>
      </div>
    );
  }
  return (
    <PcScope pc={pc} className={css.dock}>
      <nav className={css.tabs} aria-label={`Parts of ${pc.name}`}>
        {tabsOf(pc, state).map(({ id, title, icon: Icon, on: On }) => {
          const here = path[1] === id;
          return (
            <button key={id} type="button" aria-current={here ? 'page' : undefined} onClick={() => { haptic('selection'); go([pc.name, id]); }}>
              {here ? <On size={24} stroke={2.2} aria-hidden="true" /> : <Icon size={24} stroke={1.7} aria-hidden="true" />}
              {title}
            </button>
          );
        })}
      </nav>
      <button type="button" className={css.round} aria-label="Search" onClick={openSearch}><IconSearch size={24} stroke={1.8} aria-hidden="true" /></button>
    </PcScope>
  );
}

import { IconHistory, IconLock, IconSearch } from '@tabler/icons-react';
import { lockEverything } from '../act/lockAll.ts';
import { Button } from '../kit/Button.tsx';
import { Logo } from '../kit/Logo.tsx';
import { PcBadge } from '../kit/PcBadge.tsx';
import { openSearch } from '../search/open.ts';
import { findLink, getLinks } from '../state/app.ts';
import { useAllStates } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import type { Pc } from '../types/pc.ts';
import { tabsOf } from './tabs.tsx';
import css from './topLine.module.css';
import { UnlockButton } from './UnlockButton.tsx';

/** From 600 px: the PCs, the parts of the one that is open, and what holds for both. Another PC opens at the same part. */
export function TopLine({ pc, path }: { pc: Pc | null; path: string[] }) {
  const states = useAllStates();
  const link = pc && findLink(pc.name);
  const first = pc?.name ?? getLinks()[0]?.pc.name;
  const open = (name: string) => go(states.get(name)?.state === 'unpaired' ? [name, 'connect'] : [name, ...(pc && pc.name !== name && path[1] !== 'connect' ? path.slice(1) : ['overview'])]);
  return (
    <header className={css.line}>
      <nav className={css.names} aria-label="Your PCs">
        <button type="button" className={css.home} aria-label="Home" aria-current={!pc || undefined} onClick={() => go([])}><Logo /><span>Home</span></button>
        {getLinks().map(({ pc: { name }, pc: one }) => (
          <button key={name} type="button" aria-label={name} title={name} aria-current={pc?.name === name || undefined} onClick={() => open(name)}>
            <PcBadge pc={one} size={20} /><span>{name}</span>
          </button>
        ))}
      </nav>
      {pc && states.get(pc.name)?.state !== 'unpaired' && (
        <nav className={css.parts} aria-label={`Parts of ${pc.name}`}>
          {tabsOf(pc, states.get(pc.name)).map(({ id, title }) => (
            <button key={id} type="button" aria-current={path[1] === id ? 'page' : undefined} onClick={() => go([pc.name, id])}>{title}</button>
          ))}
        </nav>
      )}
      <span className={css.gap} />
      {link && <UnlockButton link={link} />}
      <button type="button" className={css.search} aria-label="Search everything" title="Search everything" onClick={openSearch}>
        <IconSearch size={20} stroke={1.6} aria-hidden="true" /><span>Search</span><kbd>{/Mac/.test(navigator.userAgent) ? '⌘' : 'Ctrl'} K</kbd>
      </button>
      <span className={css.both}>
        <Button kind="plain" icon={IconHistory} label="Activity" onClick={() => go([first, 'settings', 'activity'])} />
        <Button kind="plain" icon={IconLock} label="Lock everything" onClick={lockEverything} />
      </span>
    </header>
  );
}

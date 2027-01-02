import { IconHistory, IconLock, IconLogout, IconSearch } from '@tabler/icons-react';
import { lockEverything } from '../act/lockAll.ts';
import { Button } from '../kit/Button.tsx';
import { Logo } from '../kit/Logo.tsx';
import { PcBadge } from '../kit/PcBadge.tsx';
import { askSignOut } from '../login/SignOut.tsx';
import { openSearch } from '../search/open.ts';
import { findLink, getConfig, getLinks } from '../state/app.ts';
import { useAllStates } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { inTelegram } from '../telegram/telegram.ts';
import type { Pc } from '../types/pc.ts';
import { firstPc, samePage } from './switching.ts';
import { tabsOf } from './tabs.tsx';
import css from './topLine.module.css';
import { PcSwitch } from './PcSwitch.tsx';
import { UnlockButton } from './UnlockButton.tsx';

/** From 600 px: the PCs, the parts of the one that is open, and what holds for both. Another PC opens at the same part. */
export function TopLine({ pc, path }: { pc: Pc | null; path: string[] }) {
  const states = useAllStates();
  const link = pc && findLink(pc.name);
  const open = (name: string) => go(states.get(name)?.state === 'unpaired' ? [name, 'connect'] : pc?.name === name ? [name, 'overview'] : samePage(name, path));
  // From four PCs the line has no room for all names: the open one stays, the others are behind one mark.
  const all = getLinks().map((one) => one.pc);
  const many = all.length > 3;
  return (
    <header className={css.line}>
      <nav className={css.names} aria-label="Your PCs">
        <button type="button" className={css.home} aria-label="Home" aria-current={!pc || undefined} onClick={() => go([])}><Logo /><span>Home</span></button>
        {(many ? all.filter((one) => one.name === pc?.name) : all).map((one) => (
          <button key={one.name} type="button" aria-label={one.name} title={one.name} aria-current={pc?.name === one.name || undefined} onClick={() => open(one.name)}>
            <PcBadge pc={one} size={20} /><span>{one.name}</span>
          </button>
        ))}
      </nav>
      {many && <span className={css.others}><PcSwitch others={all.filter((one) => one.name !== pc?.name)} onPick={open} /></span>}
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
        <Button kind="plain" icon={IconHistory} label="Activity" current={path[2] === 'activity'} onClick={() => go([pc?.name ?? firstPc()!, 'settings', 'activity'])} />
        <Button kind="plain" icon={IconLock} label="Lock everything" onClick={lockEverything} />
        {!pc && !inTelegram && getLinks().some((one) => states.get(one.pc.name)?.lookUntil != null)
          && <Button kind="plain" icon={IconLogout} label="Sign out" onClick={() => askSignOut(findLink(getConfig().pc)!)} />}
      </span>
    </header>
  );
}

import { IconSearch } from '@tabler/icons-react';
import { Button } from '../kit/Button.tsx';
import { PcBadge } from '../kit/PcBadge.tsx';
import lines from '../kit/screen.module.css';
import { openSearch } from '../search/open.ts';
import { findLink, getLinks } from '../state/app.ts';
import { useLinkState } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { haptic } from '../telegram/haptic.ts';
import type { Pc } from '../types/pc.ts';
import css from './header.module.css';
import { PcSwitch } from './PcSwitch.tsx';
import { samePage } from './switching.ts';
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
      {part ? <div className={`${css.part} ${lines.names}`}><h1>{part.title}</h1><p>{pc.name}</p></div> : <p className={css.name}>{pc.name}</p>}
      {link && <UnlockButton link={link} />}
      <Button kind="plain" icon={IconSearch} label="Search everything" onClick={openSearch} />
      <Others pc={pc} path={path} />
    </header>
  );
}

/** One other PC: its sign switches to it. From three PCs on one mark opens the list of them (ui-shell 7.2). */
function Others({ pc, path }: { pc: Pc; path: string[] }) {
  const others = getLinks().filter((other) => other.pc.name !== pc.name).map((other) => other.pc);
  const to = (name: string) => { haptic('selection'); go(samePage(name, [pc.name, ...path])); };
  if (others.length > 1) return <PcSwitch others={others} onPick={to} />;
  return others.map((other) => (
    <button key={other.name} type="button" className={css.switch} aria-label={`Switch to ${other.name}`} title={`Switch to ${other.name}`} onClick={() => to(other.name)}>
      <PcBadge pc={other} size={24} />
    </button>
  ));
}

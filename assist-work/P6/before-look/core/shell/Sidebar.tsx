import { IconActivity, IconDeviceMobile, IconHome, IconInfoCircle, IconLock, IconSearch } from '@tabler/icons-react';
import { lockEverything } from '../act/lockAll.ts';
import { Button } from '../kit/Button.tsx';
import { Lamp, PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { openSearch } from '../search/open.ts';
import { getLinks } from '../state/app.ts';
import { useLinkState } from '../state/hooks.ts';
import { go, usePath } from '../state/nav.ts';
import type { Size } from '../state/size.ts';
import type { Pc } from '../types/pc.ts';
import css from './sidebar.module.css';
import { tabsOf } from './tabs.tsx';

/** Both lines with their stations. In a narrower window a strip of icons: the PC on view, and the mark of the other. */
export function Sidebar({ pc, size }: { pc: Pc | null; size: Size }) {
  const path = usePath();
  const links = getLinks();
  const first = pc?.name ?? links[0]?.pc.name;
  if (size === 'rail') {
    return (
      <nav className={css.rail} aria-label="Your PCs">
        <button type="button" aria-label="Home" title="Home" aria-current={!pc || undefined} onClick={() => go([])}><IconHome size={24} stroke={1.7} aria-hidden="true" /></button>
        {links.map((link) => (
          <PcScope key={link.pc.name} pc={link.pc} className={css.stop}>
            <button type="button" aria-label={link.pc.name} title={link.pc.name} aria-current={pc?.name === link.pc.name || undefined}
              onClick={() => go([link.pc.name, ...(path[1] ? path.slice(1) : ['overview'])])}><PcBadge size={32} /></button>
            {pc?.name === link.pc.name && <Stations pc={link.pc} at={path[1]} />}
          </PcScope>
        ))}
        <button type="button" className={css.last} aria-label="Search" title="Search" onClick={openSearch}><IconSearch size={24} stroke={1.7} aria-hidden="true" /></button>
      </nav>
    );
  }
  return (
    <nav className={css.side} aria-label="Your PCs">
      <button type="button" className={css.search} onClick={openSearch}>
        <IconSearch size={18} stroke={1.8} aria-hidden="true" /><span>Search</span><kbd>{/Mac/.test(navigator.userAgent) ? '⌘' : 'Ctrl'} K</kbd>
      </button>
      <button type="button" className={css.home} aria-current={!pc || undefined} onClick={() => go([])}>
        <IconHome size={20} stroke={1.8} aria-hidden="true" />Your PCs
      </button>
      {links.map((link) => <Line key={link.pc.name} pc={link.pc} at={pc?.name === link.pc.name ? path[1] : undefined} />)}
      <div className={css.foot}>
        <Button kind="plain" icon={IconActivity} label="Activity" onClick={() => go([first, 'settings', 'activity'])} />
        <Button kind="plain" icon={IconDeviceMobile} label="Paired devices" onClick={() => go([first, 'settings', 'paired'])} />
        <Button kind="plain" icon={IconInfoCircle} label="This app" onClick={() => go([first, 'settings', 'app'])} />
        <Button kind="plain" icon={IconLock} label="Lock everything" onClick={lockEverything} />
      </div>
    </nav>
  );
}

function Line({ pc, at }: { pc: Pc; at?: string }) {
  const { state } = useLinkState(pc.name);
  return (
    <PcScope pc={pc} className={css.line}>
      <button type="button" className={css.head} onClick={() => go(state === 'unpaired' ? [pc.name, 'connect'] : [pc.name, 'overview'])}>
        <PcBadge size={28} /><span>{pc.name}</span><Lamp state={state} />
      </button>
      {state === 'unpaired' ? <p className={css.hint}>Not connected</p> : <Stations pc={pc} at={at} />}
    </PcScope>
  );
}

function Stations({ pc, at }: { pc: Pc; at?: string }) {
  return (
    <ul className={css.stations}>
      {tabsOf(pc, useLinkState(pc.name)).map(({ id, title, icon: Icon, on: On }) => (
        <li key={id}>
          <button type="button" aria-current={at === id ? 'page' : undefined} aria-label={`${title}, ${pc.name}`} title={title} onClick={() => go([pc.name, id])}>
            {at === id ? <On size={22} stroke={2.2} aria-hidden="true" /> : <Icon size={22} stroke={1.7} aria-hidden="true" />}
            <span>{title}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

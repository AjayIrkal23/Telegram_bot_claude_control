import { IconActivity, IconLock } from '@tabler/icons-react';
import { lockEverything } from '../act/lockAll.ts';
import { Button } from '../kit/Button.tsx';
import { PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { getLinks } from '../state/app.ts';
import { useActivity, useAllStates, usePcs } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { useSize } from '../state/size.ts';
import { openOutside } from '../telegram/telegram.ts';
import { Lately } from './Activity.tsx';
import css from './home.module.css';
import { PcCard } from './PcCard.tsx';

/** Both PCs at one look. Everything daily is one tap away. */
export function Home() {
  const links = getLinks();
  const size = useSize();
  const states = useAllStates();
  useActivity();
  // A page that another PC than the first delivers reaches only that one (contracts 2).
  const elsewhere = usePcs().filter((pc) => !links.some((link) => link.pc.name === pc.name));
  return (
    <div className={css.home}>
      <header className={css.top}>
        <h1>{links.length > 1 ? 'Your PCs' : 'Your PC'}</h1>
        {size === 'phone' && (
          <>
            <Button kind="plain" icon={IconActivity} label="Activity" onClick={() => go([links[0].pc.name, 'settings', 'activity'])} />
            <Button kind="plain" icon={IconLock} label="Lock everything" onClick={lockEverything} />
          </>
        )}
      </header>
      <div className={css.cards}>
        {links.map((link) => (
          <div key={link.pc.name} className={css.column}>
            <PcCard link={link} />
            {size === 'wide' && states.get(link.pc.name)?.state === 'ready' && <PcScope pc={link.pc}><Lately /></PcScope>}
          </div>
        ))}
        {elsewhere.map((pc) => (
          <div key={pc.name} className={css.elsewhere}>
            <PcBadge pc={pc} size={28} />
            <p>{pc.name}: open {pc.host}</p>
            <Button onClick={() => openOutside(`https://${pc.host}/`)}>Open</Button>
          </div>
        ))}
      </div>
    </div>
  );
}

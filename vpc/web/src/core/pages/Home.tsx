import { IconHistory, IconLock } from '@tabler/icons-react';
import { useCallback, useEffect, useState } from 'react';
import { lockEverything } from '../act/lockAll.ts';
import { Button } from '../kit/Button.tsx';
import { Logo } from '../kit/Logo.tsx';
import { PcScope } from '../kit/PcBadge.tsx';
import { PcPicture } from '../kit/PcPicture.tsx';
import { getLinks } from '../state/app.ts';
import { useActivity, usePcs } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { useSize } from '../state/size.ts';
import { openOutside } from '../telegram/telegram.ts';
import type { Facts } from '../types/home.ts';
import type { Link } from '../types/link.ts';
import type { PcName } from '../types/pc.ts';
import { APP_NAME } from '../name.ts';
import { State } from './Away.tsx';
import css from './home.module.css';
import { Lately, Load, Needs, Running, Terminals } from './HomeLists.tsx';
import { Named, PcColumn } from './PcColumn.tsx';
import { useFacts } from './useFacts.ts';

/** Both PCs at one look, side by side, and below or beside them what needs him and what goes on. */
export function Home() {
  const links = getLinks();
  const phone = useSize() === 'phone';
  useActivity();
  const [facts, setFacts] = useState<Record<PcName, Facts>>({});
  const tell = useCallback((name: PcName, now: Facts) => setFacts((old) => ({ ...old, [name]: now })), []);
  // A page that another PC than the first delivers reaches only that one (contracts 2).
  const elsewhere = usePcs().filter((pc) => !links.some((link) => link.pc.name === pc.name));
  const all = links.flatMap(({ pc }) => (facts[pc.name] ? [{ pc, facts: facts[pc.name] }] : []));
  return (
    <div className={css.home} data-phone={phone || undefined}>
      {links.map((link) => <PcScope key={link.pc.name} pc={link.pc} style={{ display: 'contents' }}><Source link={link} withLog={!phone} tell={tell} /></PcScope>)}
      {phone && (
        <header className={css.top}>
          <h1><Logo /><span className="vh">{APP_NAME}</span></h1>
          <Button kind="plain" icon={IconHistory} label="Activity" onClick={() => go([links[0].pc.name, 'settings', 'activity'])} />
          <Button kind="plain" icon={IconLock} label="Lock everything" onClick={lockEverything} />
        </header>
      )}
      <div className={css.pcs}>
        {links.map((link) => <PcColumn key={link.pc.name} link={link} facts={facts[link.pc.name]} wide={!phone} />)}
        {elsewhere.map((pc) => (
          <PcScope key={pc.name} pc={pc} className={css.pc}>
            <div className={css.picture}><PcPicture pc={pc} /></div>
            <div className={css.who}><p><Named pc={pc} wide={!phone} /></p></div>
            <State says={`${pc.name}: open ${pc.host}`}><Button onClick={() => openOutside(`https://${pc.host}/`)}>Open {pc.name}</Button></State>
          </PcScope>
        ))}
      </div>
      <div className={css.lists}>
        <Needs all={all} brief={!phone} />
        {phone && <Load all={all} />}
        <Terminals all={all} />
        <Running />
        {!phone && <Lately all={all} />}
      </div>
    </div>
  );
}

/** Asks one PC for what Home shows of it; a component, because there may be any number of PCs. */
function Source({ link, withLog, tell }: { link: Link; withLog: boolean; tell: (name: PcName, facts: Facts) => void }) {
  const facts = useFacts(link, withLog);
  useEffect(() => tell(link.pc.name, facts), [link.pc.name, facts, tell]);
  return null;
}

import { IconHistory, IconLock, IconLogout } from '@tabler/icons-react';
import { startTransition, useCallback, useEffect, useState } from 'react';
import { lockEverything } from '../act/lockAll.ts';
import { askSignOut } from '../login/SignOut.tsx';
import { Button } from '../kit/Button.tsx';
import { Logo } from '../kit/Logo.tsx';
import { PcScope } from '../kit/PcBadge.tsx';
import { PcPicture } from '../kit/PcPicture.tsx';
import { firstPc } from '../shell/switching.ts';
import { findLink, getConfig, getLinks } from '../state/app.ts';
import { useActivity, useAllStates, usePcs } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { useSize } from '../state/size.ts';
import { inTelegram, openOutside } from '../telegram/telegram.ts';
import type { Facts } from '../types/home.ts';
import type { Link } from '../types/link.ts';
import type { PcName } from '../types/pc.ts';
import { APP_NAME } from '../name.ts';
import { State } from './Away.tsx';
import css from './home.module.css';
import { Lately, Load, Needs, Running, Terminals } from './HomeLists.tsx';
import { Named, PcColumn } from './PcColumn.tsx';
import { useBotNeed } from './useBotNeed.ts';
import { useFacts } from './useFacts.ts';

/** All PCs at one look,side by side, and below or beside them what needs him and what goes on. */
export function Home() {
  const links = getLinks();
  const phone = useSize() === 'phone';
  useActivity();
  const [facts, setFacts] = useState<Record<PcName, Facts>>({});
  // A transition, because after a sleep many values come at once: React ends the app at the fiftieth plain update that follows a drawing.
  const tell = useCallback((name: PcName, now: Facts) => startTransition(() => setFacts((old) => ({ ...old, [name]: now }))), []);
  // A page that another PC than the first delivers reaches only that one (contracts 2).
  const elsewhere = usePcs().filter((pc) => !links.some((link) => link.pc.name === pc.name));
  const all = links.flatMap(({ pc }) => (facts[pc.name] ? [{ pc, facts: facts[pc.name] }] : []));
  const states = useAllStates();
  // Signed in with the password: every such browser is signed out where he stands (contracts 25.5).
  const guest = !inTelegram && links.some(({ pc }) => states.get(pc.name)!.lookUntil !== null);
  const botNeed = useBotNeed();
  const one = usePcs().length === 1;
  return (
    <div className={css.home} data-phone={phone || undefined}>
      {links.map((link) => <PcScope key={link.pc.name} pc={link.pc} style={{ display: 'contents' }}><Source link={link} withLog={!phone} tell={tell} /></PcScope>)}
      {phone && (
        <header className={css.top}>
          <h1><Logo /><span className="vh">{APP_NAME}</span></h1>
          <Button kind="plain" icon={IconHistory} label="Activity" onClick={() => go([firstPc()!, 'settings', 'activity'])} />
          <Button kind="plain" icon={IconLock} label="Lock everything" onClick={lockEverything} />
          {guest && <Button kind="plain" icon={IconLogout} label="Sign out" onClick={() => askSignOut(findLink(getConfig().pc)!)} />}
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
        <Needs all={all} brief={!phone} more={botNeed} />
        {phone && <Load all={all} cards={links.length + elsewhere.length} />}
        <Terminals all={all} />
        <Running />
        {!phone && <Lately all={all} />}
        <div><Button onClick={() => go([firstPc() ?? getConfig().pc, 'settings', 'pcs', ...(one ? ['add'] : [])])}>{one ? 'Add another PC' : 'Your PCs'}</Button></div>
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

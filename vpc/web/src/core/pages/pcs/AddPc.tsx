/**
 * "Add a PC" (ui-shell 7.1): the installer, an invitation, and the wait until the new PC shows up. The line of the invitation
 * is a secret: it lives in this page only, behind dots, and never stands in a message.
 */
import { IconCopy } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useAct } from '../../act/useAct.ts';
import { Button } from '../../kit/Button.tsx';
import { Segmented } from '../../kit/Fields.tsx';
import { Row, Section, Toggle } from '../../kit/Rows.tsx';
import { Screen } from '../../kit/Screen.tsx';
import { formatWhen } from '../../lib/format.ts';
import { renewWorkers } from '../../pwa/worker.ts';
import { getConfig } from '../../state/app.ts';
import { useLink, useLinkState } from '../../state/hooks.ts';
import { keep } from '../../state/keep.ts';
import { go } from '../../state/nav.ts';
import { toast } from '../../state/overlays.ts';
import { INVITE_S, INVITED } from '../../state/pcs.ts';
import { openOutside } from '../../telegram/telegram.ts';
import type { PcsTopic } from '../../types/pcs.ts';
import { Installer } from './Installer.tsx';
import css from './pcs.module.css';
import { joinedHere, linkOf, tokenThere } from './usePcs.ts';

export function AddPc({ data }: { data: PcsTopic }) {
  const listing = data.peers.find((peer) => peer.host === data.listing);
  const [others, setOthers] = useState<'no' | 'yes' | null>(null);
  if (data.listing !== data.me.host) {
    const name = listing?.name ?? 'Another PC';
    const open = () => (linkOf(data.listing) ? go([name, 'settings', 'pcs', 'add']) : openOutside(`https://${data.listing}/`));
    return (
      <Screen title="Add a PC">
        <div className={css.stack}>
          <p className={css.say}>{name} lists all your PCs. Make the invitation there.</p>
          <div className={css.answers}><Button kind="primary" onClick={open}>Open {name}’s page</Button></div>
        </div>
      </Screen>
    );
  }
  return (
    <Screen title="Add a PC">
      <div className={css.stack}>
      <p className={css.say}>Do other people use the new PC?</p>
      <Segmented label="Do other people use the new PC?" value={others ?? ''} options={[{ v: 'no', label: 'No' }, { v: 'yes', label: 'Yes' }]}
        onChange={(value) => setOthers(value as 'no' | 'yes')} />
      {others && (
        <>
          <Section title="1. Get the installer onto the new PC">
            <Installer data={data} shared={others === 'yes'} />
            {data.installer && <p className={css.note}>Or copy the file from another of your PCs.</p>}
          </Section>
          <Invitation key={others} data={data} shared={others === 'yes'} />
          <Joined data={data} />
        </>
      )}
      </div>
    </Screen>
  );
}

function Invitation({ data, shared }: { data: PcsTopic; shared: boolean }) {
  const act = useAct();
  const link = useLink();
  const { loginOffered } = useLinkState();
  // The greeting says whether a web login is set, and it may have been set since this page connected.
  useEffect(() => { void link?.offer(); }, [link]);
  const { me, bot: ownBot } = data;
  const [bot, setBot] = useState(!shared);
  const [login, setLogin] = useState(false);
  const [made, setMade] = useState<{ line: string; until: number } | null>(null);
  const [shown, setShown] = useState(false);

  const make = async () => {
    const answer = await act('vpc.pc.invite', { bot: bot && Boolean(ownBot.username), login },
      { ownEnd: true, vars: { note: bot && ownBot.username ? ' It holds the token of your bot.' : '' } }) as { line: string; until: number };
    keep.setItem(INVITED, String(answer.until));
    setMade(answer);
    setShown(false);
  };
  const copy = () => navigator.clipboard.writeText(made!.line).then(() => toast('Invitation copied'), () => toast('Copying is not allowed here. Show it and copy it.', 'warn'));
  const voided = async () => { await act('vpc.pc.uninvite'); setMade(null); };
  const open = made ?? data.invite;
  const used = joinedHere(data);                    // it works once: then nobody needs its line any more

  return (
    <Section title="2. Make an invitation">
      {ownBot.username && <Row title={`Let it use the same bot (@${ownBot.username})`} end={<Toggle label="Let it use the same bot" checked={bot} onChange={setBot} />} />}
      {shared && ownBot.username && (
        <p className={css.note}>{tokenThere('the new PC')}</p>
      )}
      {loginOffered && !me.shared && <Row title="Show it after my web login" end={<Toggle label="Show it after my web login" checked={login} onChange={setLogin} />} />}
      {made && !used ? (
        <div className={css.block}>
          <p className={css.line} data-shown={shown || undefined}>{shown ? made.line : '•'.repeat(24)}</p>
          <div className={css.answers}>
            <Button onClick={() => setShown(!shown)}>{shown ? 'Hide' : 'Show'}</Button>
            <Button kind="primary" icon={IconCopy} onClick={copy}>Copy</Button>
          </div>
          <p className={css.say}>Works once, until {formatWhen(made.until)}. Whoever has it can add a PC to yours. Take it over on a stick, by your own mail, or open this page in the browser of the new PC; not through the chat of the bot.</p>
          <Button onClick={voided}>Cancel the invitation</Button>
        </div>
      ) : (
        <div className={css.block}>
          {open && <p className={css.say}>Made at {formatWhen(open.until - INVITE_S)}, {used ? `used by ${used.name}` : 'not used yet'}.</p>}
          <Button kind={used ? 'soft' : 'primary'} onClick={make}>{open ? 'Make a new one' : 'Make an invitation'}</Button>
        </div>
      )}
    </Section>
  );
}

/** The new PC shows up by itself: a peer that joined after the invitation was made here. */
function Joined({ data }: { data: PcsTopic }) {
  const joined = joinedHere(data);
  const known = joined && getConfig().pcs.some((pc) => pc.host === joined.host);
  // Another address: the page has to load anew before it may speak to it.
  const load = async () => {
    await renewWorkers().catch(() => {});
    window.location.replace(`?pc=${encodeURIComponent(joined!.name)}&view=overview`);
  };
  return (
    <Section title="3. Open the file on the new PC and paste it there">
      <p className={css.say} role="status">
        {!joined ? `The new PC shows up here by itself.${data.invite ? ' Waiting for a new PC …' : ''}`
          : joined.page === 'none' ? `${joined.name} joined. Open the chat, tap ${joined.name}, Open, and enter the code that its setup shows.`
            : `${joined.name} joined.`}
      </p>
      {joined && joined.page !== 'none' && (
        <div className={css.answers} data-foot>
          <Button kind="primary" onClick={known ? () => go([joined.name, 'overview']) : load}>{known ? `Open ${joined.name}` : 'Load again and open it'}</Button>
        </div>
      )}
    </Section>
  );
}

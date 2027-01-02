/**
 * "Your PCs" (ui-shell 7.1, contracts 27.6): each PC with how it is reached and which version it runs, one more PC, and the
 * bot that they share. It shows the topic `pcs` of the PC whose page is open.
 */
import { Fragment, useState } from 'react';
import { runAct } from '../../act/runAct.tsx';
import { Button } from '../../kit/Button.tsx';
import { PcBadge, PcScope } from '../../kit/PcBadge.tsx';
import { Row, Section } from '../../kit/Rows.tsx';
import { Screen } from '../../kit/Screen.tsx';
import { ErrorState, Loading } from '../../kit/States.tsx';
import { formatWhen } from '../../lib/format.ts';
import { getConfig } from '../../state/app.ts';
import { useLink, usePc } from '../../state/hooks.ts';
import { go } from '../../state/nav.ts';
import type { PcsTopic, PeerRow } from '../../types/pcs.ts';
import { AddPc } from './AddPc.tsx';
import { NewToken } from './NewToken.tsx';
import css from './pcs.module.css';
import { PcSheet } from './PcSheet.tsx';
import { takeOff } from './takeOff.tsx';
import { botAlone, linkOf, reach, usePcsTopic } from './usePcs.ts';

export function PcsPage({ rest = [] }: { rest?: string[] }) {
  const { data, error } = usePcsTopic();
  const link = useLink();
  if (!data) return <Screen title="Your PCs">{error ? <ErrorState error={error} onRetry={() => link?.readAnew()} /> : <Loading />}</Screen>;
  return rest[0] === 'add' ? <AddPc data={data} /> : <List data={data} />;
}

function List({ data }: { data: PcsTopic }) {
  const pc = usePc();
  const [open, setOpen] = useState<string | null>(null);
  const [token, setToken] = useState(false);
  const { me, peers, joining } = data;
  const alone = botAlone(data);
  const row = peers.find((peer) => peer.name === open);
  const take = async (name: string, peer?: PeerRow) => { setOpen(null); if (await takeOff(data, name, peer).catch(() => false)) setToken(true); };
  return (
    <Screen title="Your PCs">
      <div className={css.stack}>
      <BotTrouble data={data} onToken={() => setToken(true)} />
      {data.lost && <p className={css.say} role="status">{data.lost} listed your other PCs. Join them again: make an invitation here.</p>}
      {joining && (
        <p className={css.say} role="status">
          {/* After a refusal nothing is tried any more, but a reason alone does not say so (contracts 27.5); an older PC sends no `tries`. */}
          {joining.error ? <span className={css.warn}>{joining.error}</span> : `This PC has not told ${joining.name} yet that it is there.`}
          {(joining.tries ?? !joining.error)
            && ` ${joining.error ? 'This PC' : 'It'} tries until ${formatWhen(joining.until)}.`}
        </p>
      )}
      <Section>
        <PcLine name={me.name} note={['this one', me.shared ? 'shared' : 'yours alone', me.build && `version ${me.build}`]} onClick={() => setOpen(me.name)} />
        {peers.map((peer) => (
          <div key={peer.host}>
            <PcLine name={peer.name} old={peer.old_token} note={[reach(peer), peer.shared ? 'shared' : 'yours alone', peer.build && `version ${peer.build}`]}
              onClick={() => setOpen(peer.name)} />
            {peer.claims_alone && <Claim data={data} peer={peer} />}
          </div>
        ))}
      </Section>
      {alone.length > 0 && (
        <Section title="On this bot, without the app">
          {alone.map((name) => <Row key={name} title={name} end={<Button kind="danger" onClick={() => take(name)}>Take off the list</Button>} />)}
        </Section>
      )}
      <div className={css.answers}>
        <Button kind="primary" onClick={() => go([pc.name, 'settings', 'pcs', 'add'])}>Add a PC</Button>
      </div>
      <Bot data={data} onToken={() => setToken(true)} />
      </div>
      {open && <PcSheet data={data} name={open} row={row} onClose={() => setOpen(null)} onTakeOff={() => take(open, row)} />}
      {token && <NewToken data={data} onClose={() => setToken(false)} />}
    </Screen>
  );
}

/** A PC with the sign of its own, also one that this page does not reach yet. */
function PcLine({ name, note, old, onClick }: { name: string; note: (string | false | undefined | '')[]; old?: boolean; onClick: () => void }) {
  const known = getConfig().pcs.find((one) => one.name === name);
  // Each part stays whole: a version was broken at one of its dashes.
  const parts = note.filter(Boolean).map((part, i) => <Fragment key={part as string}>{i > 0 && ' · '}<span className={css.whole}>{part}</span></Fragment>);
  const row = <Row lead={known && <PcBadge pc={known} size={24} />} title={`${name}${old ? ' · still has the old token' : ''}`} note={parts} onClick={onClick} />;
  return known ? <PcScope pc={known}>{row}</PcScope> : row;
}

/** A PC that was shared says that only he uses it now: what a shared PC says of itself opens nothing here by itself (27.8). */
function Claim({ data, peer }: { data: PcsTopic; peer: PeerRow }) {
  const answer = (yes: boolean) => {
    const before = yes ? undefined : `Keep ${peer.name} as a PC that others use? ${data.me.name} asks again only when ${peer.name} says something new.`;
    return runAct(linkOf(data.me.host)!, 'vpc.pc.alone', { host: peer.host, yes }, { vars: { name: peer.name }, before });
  };
  return (
    <div className={css.claim}>
      <p>{peer.name} says that only you use it now. Is that right?</p>
      <div className={css.answers}>
        <Button onClick={() => answer(true)}>Yes</Button>
        <Button onClick={() => answer(false)}>No</Button>
      </div>
    </div>
  );
}

/** What the chat cannot tell him, because it is the chat that is broken (26.7). */
function BotTrouble({ data: { bot }, onToken }: { data: PcsTopic; onToken: () => void }) {
  const text = bot.state === 'none' ? 'No bot. Give this PC one: New token.'
    : bot.state === 'token' ? 'Telegram refuses the token of your bot.'
      : bot.state === 'foreign' ? 'Another program uses the token of your bot and takes messages away.'
        : bot.state === 'webhook' ? `Another service receives the messages of your bot: ${bot.webhook ?? 'an unknown one'}. To take it over, enter the token that the bot has now.` : '';
  if (!text) return null;
  return (
    <div className={css.claim} role="status">
      <p className={bot.state === 'none' ? undefined : css.warn}>{text}</p>
      {bot.state !== 'none' && <div className={css.answers}><Button onClick={onToken}>{bot.state === 'webhook' ? 'Take it over' : 'New token'}</Button></div>}
    </div>
  );
}

function Bot({ data: { me, bot }, onToken }: { data: PcsTopic; onToken: () => void }) {
  return (
    <Section title="Your bot">
      <Row title={bot.username ? `@${bot.username}` : 'No bot'} note={bot.username ? `on ${(bot.names.length ? bot.names : [me.name]).join(', ')}` : undefined} />
      {bot.old.length > 0 && bot.old.map((name) => <p key={name} className={css.note}>{name} still has the old token of this bot. At that PC: <code>sudo vpc bot</code></p>)}
      {/* With these two it stands at the top already, under what is wrong. */}
      {bot.state !== 'token' && bot.state !== 'foreign' && <div className={css.answers}><Button onClick={onToken}>New token</Button></div>}
    </Section>
  );
}

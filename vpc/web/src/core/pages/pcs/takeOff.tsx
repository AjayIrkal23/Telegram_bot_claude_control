/**
 * Taking a PC off the list (contracts 27.8): here, and at the listing PC when this page is another one's, because that one
 * knows it too. Then what is left for him to do. `true`: he wants to give the bot a new token now.
 */
import { useState } from 'react';
import { runAct } from '../../act/runAct.tsx';
import { Button } from '../../kit/Button.tsx';
import { Sheet } from '../../kit/Sheet.tsx';
import { holdPage } from '../../state/hold.ts';
import { present } from '../../state/overlays.ts';
import type { PcsTopic, PeerRow } from '../../types/pcs.ts';
import css from './pcs.module.css';
import { connected, linkOf, listed } from './usePcs.ts';

type Gone = { name: string; done: string[]; off: boolean; missed: string | null; ownBot: string | null };

/** `row`: a peer, or a PC that stands on the bot alone and is meant by its name. */
export async function takeOff(data: PcsTopic, name: string, row?: PeerRow): Promise<boolean> {
  const here = linkOf(data.me.host)!;
  const release = holdPage();        // the list changes: the page would load itself again before he has read the rest
  try {
    const args = { host: row?.host ?? name };
    const said = { vars: { name }, ownEnd: true };          // the sheet that follows has the same words as its title
    await runAct(here, 'vpc.pc.forget', args, said);
    const gone: Gone = {
      name, done: [data.me.name], off: Boolean(row) && !row!.online, missed: null,
      ownBot: row?.bot && row.bot.id !== data.bot.id ? row.bot.username : null,
    };
    const listing = data.peers.find((peer) => peer.host === data.listing);
    if (row && listing && listing.host !== row.host) {
      const link = linkOf(listing.host);
      const done = connected(link) && await runAct(link, 'vpc.pc.forget', args, said).then(() => true, () => false);
      if (done) gone.done.push(listing.name);
      else gone.missed = listing.name;
    }
    if (row?.online) gone.done.push(name);
    return await present<boolean>((answer) => <Told gone={gone} answer={answer} />);
  } finally {
    release();
  }
}

function Told({ gone: { name, done, off, missed, ownBot }, answer }: { gone: Gone; answer: (token: boolean) => void }) {
  const [open, setOpen] = useState(true);
  const close = (token: boolean) => { setOpen(false); answer(token); };
  return (
    <Sheet open={open} onClose={() => close(false)} title={`${name} is off the list`}>
      <div className={css.stack}>
      <p>Taken off the list of {listed(done)}.{off && ` ${name} is off and does it by itself when it is on.`}</p>
      {missed && <p>{missed} has to take it off too: open its page when it is on.</p>}
      {ownBot ? <p>{name} uses another bot: open the app there and take it off too. Revoke the token of @{ownBot} in BotFather. Nothing has to be entered here.</p>
        : <p>Does somebody else have that PC? Then give your bot a new token.</p>}
      <div className={css.answers}>
        {!ownBot && <Button wide onClick={() => close(true)}>New token</Button>}
        <Button wide kind="primary" autoFocus onClick={() => close(false)}>Done</Button>
      </div>
      </div>
    </Sheet>
  );
}

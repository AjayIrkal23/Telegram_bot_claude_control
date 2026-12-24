import { IconPlugConnectedX } from '@tabler/icons-react';
import { Button } from '../kit/Button.tsx';
import { NewVersion } from '../pwa/NewVersion.tsx';
import { getConfig, getLinks } from '../state/app.ts';
import { useAllStates, useNow } from '../state/hooks.ts';
import { usePath } from '../state/nav.ts';
import { openChat } from '../telegram/telegram.ts';
import css from './banners.module.css';

const LONG_MS = 30_000;
const SHORT_MS = 1500;       // a new socket after a change of the network is no outage

/** On top of every page: what is wrong with the way to a PC, and a new version of the page. */
export function Banners() {
  const path = usePath();
  const states = useAllStates();
  const links = getLinks();
  const known = links.filter((link) => states.get(link.pc.name)?.state !== 'unpaired');
  const shown = path[0] ? known.filter((link) => link.pc.name === path[0]) : known;
  // On Home the column of each PC speaks for it, on Overview the head of the page; on Home the banner comes when nothing answers at all.
  const away = shown.filter((link) => states.get(link.pc.name)?.state === 'offline' && !states.get(link.pc.name)!.changes.length);
  const out = shown.length > 0 && away.length === shown.length && !(path[1] === 'overview' && !path[2]);
  const since = Math.min(...away.map((link) => states.get(link.pc.name)?.offlineSince ?? Infinity));
  const now = useNow(out);
  const long = out && now - since > LONG_MS;
  return (
    <>
      <NewVersion />
      {out && now - since > SHORT_MS && (
        <div className={css.banner} role="status">
          <IconPlugConnectedX size={20} stroke={1.8} aria-hidden="true" />
          <p>{long ? 'Still reconnecting. The chat still works.' : 'Reconnecting…'}</p>
          {long && <Button kind="plain" onClick={() => openChat(getConfig().bot)}>Open the chat</Button>}
        </div>
      )}
    </>
  );
}

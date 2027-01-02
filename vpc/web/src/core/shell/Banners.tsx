import { IconPlugConnectedX } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { changeText } from '../act/changeActs.ts';
import { Button } from '../kit/Button.tsx';
import { NewVersion } from '../pwa/NewVersion.tsx';
import { getConfig, getLinks } from '../state/app.ts';
import { useAllStates, useNow } from '../state/hooks.ts';
import { usePath } from '../state/nav.ts';
import { listNews } from '../state/pcs.ts';
import { openChat } from '../telegram/telegram.ts';
import css from './banners.module.css';
import { cancelComing, useComing } from './useComing.ts';

const LONG_MS = 30_000;
const SHORT_MS = 1500;       // a new socket after a change of the network is no outage

/**
 * `value` as it was when a finger or the button of the mouse went down, for as long as it stays down: a line that comes then
 * moves the page under it, and the press is lost.
 */
function useSteady<T>(value: T): T {
  const [down, setDown] = useState(false);
  const kept = useRef(value);
  useEffect(() => {
    const press = () => setDown(true);
    const release = () => { window.setTimeout(() => setDown(false)); };        // the click follows the release at once
    const heard = [['pointerdown', press], ['pointerup', release], ['pointercancel', release]] as const;
    heard.forEach(([event, run]) => window.addEventListener(event, run, true));
    return () => heard.forEach(([event, run]) => window.removeEventListener(event, run, true));
  }, []);
  if (!down) kept.current = value;
  return kept.current;
}

/** On top of every page: what is wrong with the way to a PC, what still comes there, and a new version of the page. */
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
  // Looked at twice a second: by the whole second it was said half a second late, and on a phone nothing else says it.
  const now = useNow(out, SHORT_MS / 3);
  const long = out && now - since > LONG_MS;
  const strip = useSteady(out && now - since >= SHORT_MS);
  const coming = useComing();
  const list = listNews.use();
  return (
    <>
      <NewVersion />
      {list && (
        <div className={css.banner} role="status">
          <p>{list.text}</p>
          <Button kind="plain" onClick={list.load}>Load again</Button>
        </div>
      )}
      {coming.map(({ link, change }) => (
        <div key={`${link.pc.name}${change.id}`} className={css.banner}>
          <p role="status">{changeText(change, link.pc.name, true, Date.now())}</p>
          <Button kind="plain" onClick={() => cancelComing(link, change)}>Cancel</Button>
        </div>
      ))}
      {strip && (
        <div className={css.banner} role="status">
          <IconPlugConnectedX size={20} stroke={1.8} aria-hidden="true" />
          <p>{long ? 'Still reconnecting. The chat still works.' : 'Reconnecting…'}</p>
          {long && <Button kind="plain" onClick={() => openChat(getConfig().bot)}>Open the chat</Button>}
        </div>
      )}
    </>
  );
}

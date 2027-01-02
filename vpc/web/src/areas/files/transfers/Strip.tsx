import { IconPlayerPause, IconPlayerPlay } from '@tabler/icons-react';
import { useEffect, useRef } from 'react';
import { Button, go, toast } from '../../../core/index.ts';
import { usePath } from '../../../core/state/nav.ts';
import { Bar } from './Bar.tsx';
import { useLists } from './hooks/useLists.ts';
import { useLocked } from './hooks/useLocked.ts';
import { getConfig } from './lib/core.ts';
import { goesOf, type Go } from './lib/goes.ts';
import './lib/leaving.ts';
import { rateOf } from './lib/rate.ts';
import { summarize } from './lib/summary.ts';
import { files, nothingCopied, percent } from './lib/words.ts';
import { findLost, lost } from './queue/lost.ts';
import { useQueue } from './queue/store.ts';
import css from './strip.module.css';

/** The page loads the strip with its first script; what sends files comes when it is needed. */
const all = () => import('./queue/all.ts');
const CAN_WAIT = ['runs', 'checks', 'waits', 'again', 'locked'];

/** What is on its way, above the tabs of every page. The page Transfers says it itself. */
export function Strip() {
  const queue = useQueue();
  const { lists } = useLists(true);
  const path = usePath();
  const here = path[1] === 'files' && (path[2] === 'transfers' || path[2] === 'share');
  const goes = goesOf(queue, lists, useLocked(), lost.use());
  useArrivals(goes, here);
  // Files from another app that had a target when the app was closed go on by themselves; of the others he hears.
  useEffect(() => { void findLost(); if ('indexedDB' in window) void import('./inbox/inbox.ts').then(({ goOnShared }) => goOnShared()); }, []);
  const now = summarize(goes, (sent) => rateOf('strip', sent));
  if (!now || here) return null;
  const { title, note, left, part, state } = now;
  const open = () => go([path[0] ?? goes.find((one) => one.state === state)?.to ?? getConfig().pc, 'files', 'transfers']);
  // A download is the browser's, and what another device sends is that device's: here only what this page can hold up.
  const own = queue.items.some((item) => CAN_WAIT.includes(item.state)) || queue.copies.some((copy) => copy.state === 'runs');
  return (
    <section className={css.strip} data-state={state} aria-label="Transfers">
      <button type="button" className={css.open} onClick={open}>
        <span className={css.title} data-cut>{title}</span>
        <span className={css.left}>{left || (state === 'moves' ? percent(part) : '')}</span>
        {(state === 'moves' || state === 'waits' || state === 'paused') && <Bar part={part} label={title} />}
        {note && <span className={css.note} data-cut>{note}</span>}
      </button>
      {state === 'paused' ? <Button kind="plain" icon={IconPlayerPlay} label="Go on" onClick={() => all().then(({ goOnAll }) => goOnAll())} />
        : own && (state === 'moves' || state === 'waits') && <Button kind="plain" icon={IconPlayerPause} label="Pause" onClick={() => all().then(({ pauseAll }) => pauseAll())} />}
    </section>
  );
}

/** Says once that all of a go is there: the strip itself is gone by then. */
function useArrivals(goes: Go[], quiet: boolean): void {
  const before = useRef(new Map<string, Go['state']>());
  useEffect(() => {
    for (const { key, state, of, kept = 0, name, to } of goes) {
      const old = before.current.get(key);
      if (!to || !old || old === 'done' || state !== 'done' || quiet) continue;
      toast(of > 1 ? `${files(of)} are on ${to}.` : of ? `${name} is on ${to}.` : kept ? nothingCopied(kept, name, to) : '', 'info', to);
    }
    before.current = new Map(goes.map(({ key, state }) => [key, state]));
  });
}

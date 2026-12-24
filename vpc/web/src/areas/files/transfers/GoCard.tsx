import { IconArrowDown, IconArrowRight, IconArrowUp, IconPlayerPause, IconPlayerPlay, IconRefresh, IconX } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { Button, formatRate, go, PcBadge, PcScope, useAct, usePc, usePcs, useSystem } from '../../../core/index.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { pathTo } from '../lib/refs.ts';
import { shortPath } from '../lib/words.ts';
import type { Ref } from '../types/files.ts';
import { useLocked } from './hooks/useLocked.ts';
import { ItemLine, Line } from './ItemLine.tsx';
import { goOfBatch, goOfCopy, goOfRow, type Go } from './lib/goes.ts';
import { rateOf } from './lib/rate.ts';
import { sizes, why } from './lib/words.ts';
import { Answers } from './Names.tsx';
import { AHEAD } from './queue/ahead.ts';
import { dropBatch, retryBatch } from './queue/control.ts';
import { answerCopy, pauseCopy, resumeCopy, stopCopy } from './queue/copy.ts';
import { copyUnderWay, outlivesLock, underWay } from './queue/store.ts';
import css from './transfers.module.css';
import type { Batch, Copy, Item, Picked, Row } from './types.ts';

/** `~/Downloads` of the PC around it. */
function Folder({ dir, root }: { dir: Ref; root?: boolean }) {
  const { home } = usePlaces();
  const words = useSystem();
  const { name } = usePc();
  return <button type="button" className={css.folder} onClick={() => go(pathTo(name, dir, Boolean(root)))}>{shortPath(dir.path, home, words)}</button>;
}

/** The head of a go: which way, to which PC and folder, how many and how much. */
function Card({ of, dir, root, buttons, children }: { of: Go; dir: Ref; root?: boolean; buttons?: ReactNode; children: ReactNode }) {
  const pcs = usePcs();
  const [from, to] = [of.from, of.to].map((name) => pcs.find((pc) => pc.name === name));
  const Way = from && to ? IconArrowRight : to ? IconArrowUp : IconArrowDown;
  // Of a single file its own line says it.
  const figures = of.of > 1 && (of.state === 'done' ? '' : `${of.over} of ${of.of}, `) + sizes(of.sent, of.size);
  return (
    <section className={css.card} data-card aria-label={from && to ? `${from.name} to ${to.name}` : to ? `To ${to.name}` : `From ${from?.name}`}>
      <header className={css.head} data-buttons={Boolean(buttons) || undefined}>
        {from && to && <><PcBadge pc={from} size={24} /><b>{from.name}</b></>}
        <Way size={18} stroke={1.6} aria-hidden="true" />
        {(to ?? from) && <><PcBadge pc={to ?? from} size={24} /><b>{(to ?? from)!.name}</b></>}
        <PcScope pc={(to ?? from)!} className={css.where}><Folder dir={dir} root={root} /></PcScope>
        {figures && <span className={css.figures}>{figures}</span>}
        {buttons && <div className={css.buttons}>{buttons}</div>}
      </header>
      {children}
    </section>
  );
}

const Left = ({ left }: { left: Picked['left'] }) => (left.length ? (
  <details className={css.left}>
    <summary>{`${left.length} left out`}</summary>
    <ul>{left.slice(0, 100).map(({ name, why: reason }) => <li key={name}>{`${name}: ${reason}`}</li>)}</ul>
  </details>
) : null);

const FIRST: readonly Item['state'][] = ['taken', 'runs', 'checks', 'again', 'locked', 'failed'];
const QUIET = 4;

/** What he sent in one go. Of many files stand here those that move, ask or failed, and a few of the others: nobody reads five hundred rows. */
export function BatchCard({ batch, items }: { batch: Batch; items: Item[] }) {
  const mine = items.filter((item) => item.batch === batch.id);
  const loud = mine.filter(({ state }) => FIRST.includes(state));
  const quiet = mine.filter(({ state }) => !FIRST.includes(state));
  const waiting = quiet.filter(({ state }) => state === 'waits' || state === 'paused');
  const shown = [...loud, ...(waiting.length ? waiting : quiet).slice(0, QUIET)];
  const more = mine.length - shown.length;
  const full = batch.state === 'full';
  const now = goOfBatch(batch, items, useLocked());
  const [left, on] = [mine.filter(underWay).length, mine.filter(outlivesLock).length];
  // Said before it happens too, where not every file can have its address yet.
  const lock = now.lock ?? (on >= AHEAD && on < left ? `When ${batch.pc} locks itself, ${on.toLocaleString('en-GB')} of ${left.toLocaleString('en-GB')} go on, the rest after the unlock` : '');
  return (
    <Card of={now} dir={batch.dir} root={batch.root}>
      {lock && <p className={css.says}>{lock}</p>}
      {batch.note && <p className={css.says} data-asks={full || undefined}>{batch.note}</p>}
      {full && <div className={css.answers}><Button onClick={() => dropBatch(batch.id)}>Do not send</Button><Button kind="primary" onClick={() => retryBatch(batch.id)}>Try again</Button></div>}
      <ul className={css.lines}>{shown.map((item) => <ItemLine key={item.id} item={item} />)}</ul>
      {more > 0 && <p className={css.more}>{waiting.length ? `and ${more} more` : `and ${more} more are there`}</p>}
      <Left left={batch.left} />
    </Card>
  );
}

/** From one PC to the other. What was handed over goes on by itself, and the card says what the source says. */
export function CopyCard({ copy, row }: { copy: Copy; row?: Row }) {
  const { id, state, files, dir, from, to } = copy;
  const now = goOfCopy(copy, row);
  const failed = files.filter(({ code, there }) => code && !there && state !== 'taken');
  const taken = files.filter(({ code }) => code === 'exists').length;
  const rate = state === 'runs' ? rateOf(`copy ${id}`, now.sent) : 0;
  return (
    <Card of={now} dir={dir} buttons={(
      <>
        {state === 'runs' && <Button kind="plain" icon={IconPlayerPause} label="Pause the copy" onClick={() => pauseCopy(id, row)} />}
        {state === 'paused' && <Button kind="plain" icon={IconPlayerPlay} label="Go on with the copy" onClick={() => resumeCopy(id)} />}
        {(state === 'failed' || state === 'full' || state === 'stopped') && <Button kind="plain" icon={IconRefresh} label="Try the copy again" onClick={() => resumeCopy(id, row)} />}
        {copyUnderWay(copy) && <Button kind="plain" icon={IconX} label="Stop the copy" onClick={() => stopCopy(id)} />}
      </>
    )}>
      {state === 'taken' ? (
        <>
          <p className={css.says} data-asks>{taken === 1 ? `${files.find(({ code }) => code)!.name} is on ${to} already.` : `${taken} of ${files.length} are on ${to} already.`}</p>
          <div className={css.answers}><Answers onSay={(policy) => answerCopy(id, policy)} /></div>
        </>
      ) : state === 'stopped' ? <p className={css.says}>Stopped</p> : state !== 'done' && state !== 'runs' && <p className={css.says} data-asks={state === 'full' || undefined}>{state === 'paused' ? 'Paused' : now.note}</p>}
      <ul className={css.lines}>
        {state === 'runs' ? <Line name={now.name} note={[files.length > 1 ? '' : sizes(now.sent, now.size), rate ? formatRate(rate) : ''].filter(Boolean).join(', ')} part={now.size ? now.sent / now.size : 0} />
          : state === 'done' && <Line name={files.length === 1 ? files[0].as : `${files.length} files`} note={copy.note || `on ${to}`} tone="done" />}
        {failed.slice(0, 20).map(({ ref, name, code }) => <Line key={ref.b ?? ref.path} name={name} note={why(code, from, to)} tone="wrong" />)}
      </ul>
      {state === 'runs' && <p className={css.more}>{`${from} sends it by itself. You can close the app.`}</p>}
      <Left left={copy.left} />
    </Card>
  );
}

/** What only the PC knows: another device sends, a download runs, a copy goes on since before a reload. */
export function RowCard({ pc, row }: { pc: string; row: Row }) {
  const now = goOfRow(pc, row);
  const act = useAct(pc);
  const rate = rateOf(`${pc} ${row.id}`, row.done);
  const whose = row.peer || !row.device ? '' : row.dir === 'up' ? `from ${row.device}` : `to ${row.device}`;
  return (
    <Card of={now} dir={{ path: row.folder, ...(row.folder_b ? { b: row.folder_b } : {}) }} root={row.root}
      buttons={<Button kind="plain" icon={IconX} label={`Stop ${now.name}`} onClick={() => act('transfers.cancel', { id: row.id })} />}>
      <ul className={css.lines}><Line name={now.name} note={[now.of > 1 ? '' : now.note || 'as a zip', rate ? formatRate(rate) : '', whose].filter(Boolean).join(', ')} part={row.size ? row.done / row.size : undefined} /></ul>
    </Card>
  );
}

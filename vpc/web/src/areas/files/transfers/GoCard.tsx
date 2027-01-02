import { IconArrowDown, IconArrowRight, IconArrowUp, IconPlayerPause, IconPlayerPlay, IconRefresh, IconX } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { Button, formatRate, go, PcBadge, PcScope, toast, useAct, usePc, usePcs, useSystem } from '../../../core/index.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { brief, pathTo, refOf } from '../lib/refs.ts';
import { shortPath } from '../lib/words.ts';
import type { Ref } from '../types/files.ts';
import { useLocked } from './hooks/useLocked.ts';
import { ItemLine, Line } from './ItemLine.tsx';
import { goOfBatch, goOfCopy, goOfRow, shownOf, type Go } from './lib/goes.ts';
import { rateOf } from './lib/rate.ts';
import { nameOf, nothingCopied, sizes, why } from './lib/words.ts';
import { Answers } from './Names.tsx';
import { AHEAD, ROOT_AHEAD } from './queue/ahead.ts';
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
  // A lone "~" reads like a dash, and the sheets call that folder Home.
  return <button type="button" className={css.folder} onClick={() => go(pathTo(name, dir, Boolean(root)))}>{dir.path === home ? 'Home' : shortPath(dir.path, home, words)}</button>;
}

/** The head of a go: which way, to which PC and folder, how many and how much. `dir`: the folder on the PC that it goes to, where that is known. */
function Card({ of, dir, root, buttons, children }: { of: Go; dir?: Ref; root?: boolean; buttons?: ReactNode; children: ReactNode }) {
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
        {dir && <PcScope pc={(to ?? from)!} className={css.where}><Folder dir={dir} root={root} /></PcScope>}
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

/** What he sent in one go. */
export function BatchCard({ batch, items }: { batch: Batch; items: Item[] }) {
  const mine = items.filter((item) => item.batch === batch.id);
  const shown = shownOf(mine);
  const waiting = mine.some(({ state }) => state === 'waits' || state === 'paused');
  // What he has stopped is not among the others that still come.
  const more = mine.filter((item) => item.state !== 'stopped' && !shown.includes(item)).length;
  const full = batch.state === 'full';
  // No room, or the folders of a go without files were refused: no line of a file can offer the next step.
  const held = full || (batch.state === 'failed' && !mine.length);
  const now = goOfBatch(batch, items, useLocked());
  const [left, on] = [mine.filter(underWay).length, mine.filter(outlivesLock).length];
  // Said before it happens too, where not every file can have its address yet.
  const lock = now.lock ?? (on >= (batch.root ? ROOT_AHEAD : AHEAD) && on < left ? `When ${batch.pc} locks itself, ${on.toLocaleString('en-GB')} of ${left.toLocaleString('en-GB')} go on, the rest after the unlock` : '');
  return (
    <Card of={now} dir={batch.dir} root={batch.root}>
      {lock && <p className={css.says}>{lock}</p>}
      {batch.note && <p className={css.says} data-asks={full || undefined}>{batch.note}</p>}
      {held && <div className={css.answers}><Button onClick={() => dropBatch(batch.id)}>Do not send</Button><Button kind="primary" onClick={() => retryBatch(batch.id)}>Try again</Button></div>}
      <ul className={css.lines}>{shown.map((item) => <ItemLine key={item.id} item={item} />)}</ul>
      {more > 0 && <p className={css.more}>{waiting ? `and ${more} more` : `and ${more} more are there`}</p>}
      <Left left={batch.left} />
    </Card>
  );
}

/** From one PC to the other. What was handed over goes on by itself, and the card says what the source says. */
export function CopyCard({ copy, row }: { copy: Copy; row?: Row }) {
  const { id, state, files, dir, from, to } = copy;
  const now = goOfCopy(copy, row);
  const failed = files.filter(({ code, there }) => code && !there && state !== 'taken');
  const taken = files.filter(({ code }) => code === 'exists');
  const rate = state === 'runs' ? rateOf(`copy ${id}`, now.sent) : 0;
  // The file on its way keeps its line and its bar while he pauses and goes on.
  const moves = state === 'runs' || state === 'paused' || (state === 'reads' && copy.rows.length > 0);
  const kept = now.kept ?? 0;
  return (
    <Card of={now} dir={dir} buttons={(
      <>
        {state === 'runs' && <Button kind="plain" icon={IconPlayerPause} label="Pause the copy" onClick={() => pauseCopy(id, row)} />}
        {state === 'paused' && <Button kind="plain" icon={IconPlayerPlay} label="Go on with the copy" onClick={() => resumeCopy(id, row)} />}
        {(state === 'failed' || state === 'full' || state === 'stopped') && <Button kind="plain" icon={IconRefresh} label="Try the copy again" onClick={() => resumeCopy(id, row)} />}
        {copyUnderWay(copy) && <Button kind="plain" icon={IconX} label="Stop the copy" onClick={() => stopCopy(id)} />}
      </>
    )}>
      {state === 'taken' ? (
        <>
          <p className={css.says} data-asks>{taken.length === 1 ? <b>{taken[0].name}</b> : `${taken.length} of ${files.length}`}{` ${taken.length === 1 ? 'is' : 'are'} on ${to} already.`}</p>
          <div className={css.answers}><Answers onSay={(policy) => answerCopy(id, policy)} /></div>
        </>
      ) : state === 'stopped' ? <p className={css.says}>{copy.unheard || 'Stopped'}</p>
        : state === 'done' ? kept > 0 && !now.of && <p className={css.says}>{nothingCopied(kept, files[0].name, to)}</p>
          : !moves && !failed.some(({ code }) => why(code, from, to) === now.note) && <p className={css.says} data-asks={state === 'full' || undefined}>{now.note}</p>}
      <ul className={css.lines}>
        {moves ? <Line name={now.name} note={state !== 'runs' ? now.note : [now.of > 1 ? '' : now.note, rate ? formatRate(rate) : ''].filter(Boolean).join(', ')} part={now.size ? now.sent / now.size : 0} />
          : state === 'done' && (now.of > 0 || !kept) && <Line name={now.of === 1 ? now.name : `${now.of} files`} note={`on ${to}${kept ? `, ${kept} ${kept === 1 ? 'was' : 'were'} there already` : ''}`} tone="done" />}
        {failed.slice(0, 20).map(({ ref, name, code }) => <Line key={ref.b ?? ref.path} name={name} note={why(code, from, to)} tone="wrong" />)}
      </ul>
      {state === 'runs' && <p className={css.more}>{`${from} sends it by itself. You can close the app.`}</p>}
      <Left left={copy.left} />
    </Card>
  );
}

/** What only the PC knows: another device sends, a download runs, a copy goes on since before a reload. */
export function RowCard({ pc, row, there }: { pc: string; row: Row; there?: Row }) {
  const now = goOfRow(pc, row);
  const act = useAct(pc);
  const rate = rateOf(`${pc} ${row.id}`, row.done);
  const whose = row.peer || !row.device ? '' : row.dir === 'up' ? `from ${row.device}` : `to ${row.device}`;
  // The row of a copy at its source names the folder there, not the one that it goes into.
  const into = row.peer && row.dir === 'down' ? there : row;
  const stop = async () => { await act('transfers.cancel', { id: row.id }, { ownEnd: true }); toast(`Stopped ${brief(nameOf(row))}.`, 'info', pc); };
  return (
    <Card of={now} dir={into && refOf(into.folder, into.folder_b)} root={into?.root}
      buttons={<Button kind="plain" icon={IconX} label={`Stop ${now.name}`} onClick={stop} />}>
      <ul className={css.lines}><Line name={now.name} note={[now.of > 1 ? '' : now.note || 'as a zip', rate ? formatRate(rate) : '', whose].filter(Boolean).join(', ')} part={row.size ? now.sent / row.size : undefined} /></ul>
    </Card>
  );
}

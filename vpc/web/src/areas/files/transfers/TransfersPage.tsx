import { Button, Empty, Loading, requestUnlock, Row, Screen, Section, setPref, Toggle, usePref } from '../../../core/index.ts';
import { Earlier } from './Earlier.tsx';
import { BatchCard, CopyCard, RowCard } from './GoCard.tsx';
import { useLists } from './hooks/useLists.ts';
import { useLocked } from './hooks/useLocked.ts';
import { actOn, findLink, useAllStates } from './lib/core.ts';
import { canStayAwake } from './lib/device.ts';
import { LostLines } from './LostLines.tsx';
import { forgetLost, lost } from './queue/lost.ts';
import { othersOf, rowOf, shownOf } from './lib/goes.ts';
import { goOnAll, pauseAll, retryAll } from './queue/all.ts';
import { AWAKE, awakeChanged, clearQueue, copyUnderWay, underWay, useQueue } from './queue/store.ts';
import css from './transfers.module.css';

const MOVES = ['waits', 'runs', 'checks', 'again', 'locked'];

/** Everything that is on its way or was, for both PCs, in both directions, with what went through the chat. */
export function TransfersPage() {
  const queue = useQueue();
  const states = useAllStates();
  const locked = useLocked();
  const { lists, errors } = useLists(false);
  const awake = usePref(AWAKE, true);
  const others = othersOf(queue, lists);
  const running = others.filter(({ row }) => row.state === 'running');
  const { items, batches, copies } = queue;
  const [moves, paused] = [items.some(({ state }) => MOVES.includes(state)) || copies.some(({ state }) => state === 'runs'), [...items, ...copies].some(({ state }) => state === 'paused')];
  const failed = items.filter(({ state }) => state === 'failed').length + copies.filter(({ state }) => state === 'failed').length;
  const filled = new Set(items.map(({ batch }) => batch));
  // A go without a file stands here too when it asks, was refused, or left something out.
  const cards = batches.filter(({ id, state, left }) => filled.has(id) || state === 'asks' || state === 'failed' || left.length > 0);
  // Only what stands here can be cleared: a file that he has stopped does not, while others of its go still wait.
  const over = cards.some(({ id, state }) => (filled.has(id) ? shownOf(items.filter(({ batch }) => batch === id)).some((item) => !underWay(item)) : state !== 'asks')) || copies.some((copy) => !copyUnderWay(copy));
  const past = others.filter(({ row }) => row.state !== 'running');
  const answered = [...lists.values()].some(Boolean);
  const gone = lost.use().length > 0;
  const nothing = !gone && !cards.length && !copies.length && !others.length;
  const silent = [...lists].filter(([, rows]) => !rows).flatMap(([name]) => {
    if (states.get(name)?.state === 'offline') return [{ name, locked: false, text: `${name} does not answer` }];
    if (locked.has(name)) return [{ name, locked: true, text: `${name} is locked` }];
    const error = errors.get(name);
    return error ? [{ name, locked: false, text: error.msg || `${name} could not read its list` }] : [];
  });
  const clear = async () => { clearQueue(); forgetLost(); await Promise.allSettled([...lists].filter(([, rows]) => rows).map(([name]) => actOn(name, 'transfers.clear', {}))); };
  return (
    <Screen title="Transfers" actions={(
      <>
        {failed > 1 && <Button className={css.before} onClick={retryAll}>Try all again</Button>}
        {moves ? <Button kind="plain" onClick={pauseAll}>Pause all</Button> : paused && <Button kind="plain" onClick={goOnAll}>Go on</Button>}
        {(over || gone || past.length > 0) && <Button kind="plain" onClick={clear}>Clear</Button>}
      </>
    )}>
      <div className={css.asks}>
        <LostLines />
        {cards.map((batch) => <BatchCard key={batch.id} batch={batch} items={items} />)}
        {copies.map((copy) => <CopyCard key={copy.id} copy={copy} row={rowOf(copy, lists)} />)}
        {running.map(({ pc, row, there }) => <RowCard key={`${pc} ${row.id}`} pc={pc} row={row} there={there} />)}
        {silent.length > 0 && (
          <Section>
            {silent.map(({ name, locked: opens, text }) => (
              <Row key={name} title={text} note="What it has noted is not shown"
                end={opens &&<Button onClick={() => requestUnlock(findLink(name)!)}>{`Unlock ${name}`}</Button>} />
            ))}
          </Section>
        )}
        <Earlier rows={past} />
        {nothing && answered && <Empty text="Nothing is on its way" note="What you send, download or copy stands here, and what went through the chat." />}
        {nothing && !answered && !silent.length && <Loading />}
        {canStayAwake() && (
          <Section>
            <Row title="Keep the screen on while files are on their way" note="A phone that goes to sleep holds them up"
              end={<Toggle label="Keep the screen on while files are on their way" checked={awake} onChange={(on) => { setPref(AWAKE, on); awakeChanged(); }} />} />
          </Section>
        )}
      </div>
    </Screen>
  );
}

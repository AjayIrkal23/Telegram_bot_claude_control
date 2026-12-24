import { IconArrowsUpDown, IconLock, IconPlayerPause, IconPlayerPlay, IconPlugConnectedX } from '@tabler/icons-react';
import { Button, Empty, Loading, requestUnlock, Row, Screen, Section, setPref, Toggle, usePref } from '../../../core/index.ts';
import { Earlier } from './Earlier.tsx';
import { BatchCard, CopyCard, RowCard } from './GoCard.tsx';
import { useLists } from './hooks/useLists.ts';
import { actOn, findLink, useAllStates } from './lib/core.ts';
import { canStayAwake } from './lib/device.ts';
import { othersOf, rowOf } from './lib/goes.ts';
import { goOnAll, pauseAll, retryAll } from './queue/all.ts';
import { AWAKE, awakeChanged, clearQueue, copyUnderWay, useQueue } from './queue/store.ts';
import css from './transfers.module.css';

const MOVES = ['waits', 'runs', 'checks', 'again', 'locked'];

/** Everything that is on its way or was, for both PCs, in both directions, with what went through the chat. */
export function TransfersPage() {
  const queue = useQueue();
  const states = useAllStates();
  const { lists, errors } = useLists(false);
  const awake = usePref(AWAKE, true);
  const others = othersOf(queue, lists);
  const running = others.filter(({ row }) => row.state === 'running');
  const { items, batches, copies } = queue;
  const [moves, paused] = [items.some(({ state }) => MOVES.includes(state)) || copies.some(({ state }) => state === 'runs'), [...items, ...copies].some(({ state }) => state === 'paused')];
  const failed = items.filter(({ state }) => state === 'failed').length + copies.filter(({ state }) => state === 'failed').length;
  const over = items.length + copies.length > 0 && (items.some(({ state }) => ['done', 'failed', 'stopped'].includes(state)) || copies.some((copy) => !copyUnderWay(copy)));
  const past = others.filter(({ row }) => row.state !== 'running');
  const answered = [...lists.values()].some(Boolean);
  const nothing = !batches.length && !copies.length && !others.length;
  const silent = [...lists].filter(([, rows]) => !rows).flatMap(([name]) => {
    const { state = 'connecting', unlocked = false } = states.get(name) ?? {};
    if (state === 'offline') return [{ name, locked: false, text: `${name} does not answer` }];
    if (!unlocked && (state === 'ready' || state === 'locked')) return [{ name, locked: true, text: `${name} is locked` }];
    const error = errors.get(name);
    return error ? [{ name, locked: false, text: error.msg || `${name} could not read its list` }] : [];
  });
  const clear = async () => { clearQueue(); await Promise.allSettled([...lists].filter(([, rows]) => rows).map(([name]) => actOn(name, 'transfers.clear', {}))); };
  return (
    <Screen title="Transfers" actions={(
      <>
        {failed > 1 && <Button onClick={retryAll}>Try all again</Button>}
        {moves ? <Button kind="plain" icon={IconPlayerPause} onClick={pauseAll}>Pause all</Button> : paused && <Button kind="plain" icon={IconPlayerPlay} onClick={goOnAll}>Go on</Button>}
        {(over || past.length > 0) && <Button kind="plain" onClick={clear}>Clear</Button>}
      </>
    )}>
      <div className={css.asks}>
        {batches.filter(({ id, state }) => state === 'asks' || items.some((item) => item.batch === id)).map((batch) => <BatchCard key={batch.id} batch={batch} items={items} />)}
        {copies.map((copy) => <CopyCard key={copy.id} copy={copy} row={rowOf(copy, lists)} />)}
        {running.map(({ pc, row }) => <RowCard key={`${pc} ${row.id}`} pc={pc} row={row} />)}
        {silent.length > 0 && (
          <Section>
            {silent.map(({ name, locked, text }) => (
              <Row key={name} icon={locked ? IconLock : IconPlugConnectedX} title={text} note="What it has noted is not shown"
                end={locked && <Button onClick={() => requestUnlock(findLink(name)!)}>{`Unlock ${name}`}</Button>} />
            ))}
          </Section>
        )}
        <Earlier rows={past} />
        {nothing && answered && <Empty icon={IconArrowsUpDown} text="Nothing is on its way, and nothing was." />}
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

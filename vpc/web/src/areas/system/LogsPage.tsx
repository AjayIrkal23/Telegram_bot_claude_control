import { IconAdjustmentsHorizontal, IconPlayerPauseFilled, IconPlayerPlayFilled } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Button, Empty, ErrorState, Loading, Screen, SearchField, Segmented, useTopic } from '../../core/index.ts';
import { LogFilters, type Boot } from './LogFilters.tsx';
import { LogList, type Shown } from './LogList.tsx';
import css from './system.module.css';
import type { Batch, JournalRow } from './types.ts';
import { useDebounced } from './useDebounced.ts';
import { useLines } from './useLines.ts';

type Priority = 'all' | 'warning' | 'err';
const PRIORITIES = [{ v: 'all' as const, label: 'All' }, { v: 'warning' as const, label: 'Warnings' }, { v: 'err' as const, label: 'Errors' }];

/** The journal. `rest`: a system service, or `user` and a user service, when it was opened from a service. */
export function LogsPage({ rest }: { rest: string[] }) {
  const userUnit = rest[0] === 'user' ? rest[1] ?? null : null;
  const [unit, setUnit] = useState<string | null>(rest[0] === 'user' ? null : rest[0] ?? null);
  const [mine, setMine] = useState(userUnit);
  const [priority, setPriority] = useState<Priority>('all');
  const [boot, setBoot] = useState<Boot>(0);
  const [follow, setFollow] = useState(true);
  const [q, setQ] = useState('');
  const [filters, setFilters] = useState(false);
  const [before, setBefore] = useState<string | null>(null);
  const query = useDebounced(q.trim().slice(0, 200), 500);
  const filter = {
    ...(mine ? { user_unit: mine } : unit ? { unit } : {}), ...(priority === 'all' ? {} : { priority }), ...(query ? { q: query } : {}), boot,
  };
  const live = follow && boot === 0;
  const stream = useTopic<Batch<JournalRow>>('journal', { ...filter, follow: live });
  const { lines, oldest, prepend } = useLines(stream.data, stream.stale, JSON.stringify([filter, live]));
  const earlier = useTopic<Batch<JournalRow>>('journal', { ...filter, follow: false, before }, { pause: before === null });

  useEffect(() => {
    if (before !== null && earlier.data && !earlier.stale) {
      prepend(earlier.data);
      setBefore(null);
    }
    // `prepend` is a new function at every render; a new page is a new `data`.
  }, [before, earlier.data, earlier.stale]);

  const found: Shown[] = lines.map((line) => ('skipped' in line ? line : { time: line.t, tag: line.unit, text: line.msg, bad: line.prio <= 3 }));
  const shown: Shown[] = oldest && found.length ? [{ earlier: () => setBefore(oldest), busy: before !== null }, ...found] : found;
  const set = [mine ?? unit, boot === -1 && 'boot before'].filter(Boolean).length;
  const only = mine ?? unit;

  return (
    <Screen title="Logs" fill top={(
      <div className={css.filters}>
        <div className={css.line}>
          <div className={css.grow}><SearchField value={q} onChange={setQ} placeholder={only ? `Text in ${only}` : 'Text in the line'} /></div>
          <Button icon={IconAdjustmentsHorizontal} label={set ? `Filters (${set})` : 'Filters'} kind={set ? 'primary' : 'soft'} onClick={() => setFilters(true)} />
          <Button icon={follow ? IconPlayerPauseFilled : IconPlayerPlayFilled} label="Follow" pressed={follow} disabled={boot === -1} onClick={() => setFollow(!follow)} />
        </div>
        <div className={css.more}><Segmented label="Which lines" value={priority} options={PRIORITIES} onChange={setPriority} /></div>
      </div>
    )}>
      <div className={css.listBox}>
        {!shown.length && (stream.error ? <ErrorState error={stream.error} />
          : stream.data && !stream.stale ? <Empty text="No line fits." /> : <Loading />)}
        {shown.length > 0 && <LogList label="Journal" lines={shown} follow={live} />}
      </div>
      <LogFilters open={filters} onClose={() => setFilters(false)} boot={boot} onBoot={setBoot} unit={unit}
        onUnit={(next) => { setMine(null); setUnit(next); }} />
    </Screen>
  );
}

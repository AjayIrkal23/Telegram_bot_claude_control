import { IconAdjustmentsHorizontal, IconPlayerPauseFilled, IconPlayerPlayFilled } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { Button, Empty, Screen, SearchField, Segmented, toast, usePc, useSession, useTopic } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { lineFits } from './fits.ts';
import { LogFilters, type Boot } from './LogFilters.tsx';
import { LogList, type Shown } from './LogList.tsx';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { Batch, JournalRow } from './types.ts';
import { useDebounced } from './useDebounced.ts';
import { useLines } from './useLines.ts';

type Priority = 'all' | 'warning' | 'err';
const PRIORITIES = [{ v: 'all' as const, label: 'All' }, { v: 'warning' as const, label: 'Warnings' }, { v: 'err' as const, label: 'Errors' }];

/** `rest`: a system service, or `user` and a user service, when it was opened from a service. "Logs" in the list beside it starts anew. */
export function LogsPage({ rest }: { rest: string[] }) {
  return <Journal key={rest.join('/')} rest={rest} />;
}

function Journal({ rest }: { rest: string[] }) {
  const pc = usePc();
  const { state } = useSession();
  const userUnit = rest[0] === 'user' ? rest[1] ?? null : null;
  const [unit, setUnit] = useState<string | null>(rest[0] === 'user' ? null : rest[0] ?? null);
  const [mine, setMine] = useState(userUnit);
  const [priority, setPriority] = useState<Priority>('all');
  const [boot, setBoot] = useState<Boot>(0);
  const [held, setHeld] = useState<string | null>(null);     // the question whose lines he holds still
  const [q, setQ] = useState('');
  const [filters, setFilters] = useState(false);
  const [before, setBefore] = useState<string | null>(null);
  const [turn, setTurn] = useState(0);                       // after an error he asks once more
  const typed = q.trim().slice(0, 200);
  const query = useDebounced(typed, 500);
  const filter = {
    ...(mine ? { user_unit: mine } : unit ? { unit } : {}), ...(priority === 'all' ? {} : { priority }), ...(query ? { q: query } : {}), boot,
  };
  const key = JSON.stringify(filter);
  const previous = boot === -1;
  const paused = held === key;
  const live = !previous && !paused;
  // Holding still ends the reading on the PC, and what is on view stays; a new question follows again.
  const stream = useTopic<Batch<JournalRow>>('journal', { ...filter, follow: !previous, ...(turn ? { turn } : {}) }, { pause: paused });
  const { lines, oldest, first, round, prepend } = useLines(stream.data, stream.stale, key);
  const earlier = useTopic<Batch<JournalRow>>('journal', { ...filter, follow: false, before }, { pause: before === null });
  const said = useRef<unknown>(null);                        // a failure told already: the topic keeps it until its next answer

  useEffect(() => setBefore(null), [key]);
  useEffect(() => {
    if (before === null) return;
    if (earlier.error && earlier.error !== said.current) {
      said.current = earlier.error;
      toast(earlier.error.msg || `${pc.name} could not read the earlier lines.`, 'warn', pc.name);
      setBefore(null);
    } else if (earlier.data && !earlier.stale) {
      prepend(earlier.data);
      setBefore(null);
    }
    // `prepend` is a new function at every render; a new page is a new `data`.
  }, [before, earlier.data, earlier.stale, earlier.error]);

  // The PC searches; what is on view already is narrowed at once, and lines that were skipped stand only among others.
  const none = typed !== '' && !lines.some((line) => !('skipped' in line) && lineFits(line, typed));
  const fit = none ? [] : lines.filter((line) => 'skipped' in line || !typed || lineFits(line, typed));
  const found: Shown[] = fit.map((line) => ('skipped' in line ? line : { time: line.t, tag: line.unit, text: line.msg, bad: line.prio <= 3 }));
  const more = oldest !== null && found.length > 0;
  const shown: Shown[] = more ? [{ earlier: () => setBefore(oldest), busy: before !== null }, ...found] : found;
  const only = mine ?? unit;
  const chosen = [only, previous && 'the boot before'].filter(Boolean);
  const set = chosen.length;
  const narrowed = Boolean(only || query || priority !== 'all' || previous);
  const again = () => setTurn(turn + 1);
  const clear = () => { setUnit(null); setMine(null); setPriority('all'); setBoot(0); setQ(''); };
  const nothing = narrowed ? <Empty text="No line fits." action={<Button onClick={clear}>Clear filters</Button>} /> : <Empty text="The journal is empty." />;

  return (
    <Screen title="Logs" fill top={(
      <div className={css.filters}>
        <div className={css.line}>
          <div className={css.grow}><SearchField value={q} onChange={setQ} placeholder="Text" label="Text in the line" /></div>
          <Button icon={IconAdjustmentsHorizontal} label={set ? `Filters (${set})` : 'Filters'} kind={set ? 'primary' : 'soft'} onClick={() => setFilters(true)} />
          <Button icon={live ? IconPlayerPauseFilled : IconPlayerPlayFilled} label="Follow" pressed={live} disabled={previous || (live && !lines.length)}
            onClick={() => setHeld(paused ? null : key)} />
        </div>
        <div className={css.more}><Segmented label="Which lines" value={priority} options={PRIORITIES} onChange={setPriority} /></div>
        {set > 0 && <p className={`${css.more} ${css.only}`}>Only {chosen.join(', ')}</p>}
      </div>
    )}>
      <div className={css.listBox} data-stale={(stream.error && shown.length > 0) || undefined}>
        {shown.length > 0 && <Silent />}
        {shown.length > 0 && <Trouble error={stream.error} again={again} />}
        {!shown.length && (!stream.error && stream.data && !stream.stale && typed === query ? nothing
            // A search reads the whole journal first, far longer than `Loading` waits before it says that the PC has not answered.
            : !stream.error && typed && state === 'ready' ? <Empty text={`${pc.name} is searching its journal.`} note="This can take half a minute." /> : <Unread error={stream.error} again={again} />)}
        {shown.length > 0 && <LogList label="Journal" lines={shown} follow={live} first={more ? first - 1 : first} round={round} />}
      </div>
      <LogFilters open={filters} onClose={() => setFilters(false)} boot={boot} onBoot={setBoot} unit={only}
        onUnit={(next) => { setMine(null); setUnit(next); }} />
    </Screen>
  );
}

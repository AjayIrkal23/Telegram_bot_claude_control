import { IconShieldFilled } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Empty, formatBytes, Screen, SearchField, Segmented, VirtualList } from '../../core/index.ts';
import { FileName } from '../../core/kit/FileName.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Silent } from '../overview/Silent.tsx';
import { programsThatFit } from './fits.ts';
import { ProcessSheet } from './ProcessSheet.tsx';
import { asTree, type Placed, type Sort } from './procTree.ts';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { ProcRow, Procs } from './types.ts';
import { useDebounced } from './useDebounced.ts';
import { useKept } from './useKept.ts';

const SORTS = [{ v: 'cpu' as const, label: 'CPU' }, { v: 'mem' as const, label: 'Memory' }, { v: 'name' as const, label: 'Name' }];
const DEPTHS = 6;

/** `rest`: what to search for. "Processes" in the list beside it starts anew. */
export function ProcessesPage({ rest }: { rest: string[] }) {
  return <Programs key={rest[0] ?? ''} asked={rest[0] ?? ''} />;
}

/** The running programs, searched and sorted on the PC; a tap opens what can be done with one. */
function Programs({ asked }: { asked: string }) {
  const [q, setQ] = useState(asked);
  const [sort, setSort] = useState<Sort>('cpu');
  const [tree, setTree] = useState(false);
  const [picked, setPicked] = useState<ProcRow | null>(null);
  const typed = q.trim().slice(0, 100);
  const query = useDebounced(typed);
  const { data, error, stale, again } = useAsked<Procs>('procs', { sort, q: query, tree });
  // While he types or sorts the last list stays, greyed and narrowed to what he has typed, until the PC has the next one.
  const every = useKept(data, error)?.rows ?? [];
  const rows = programsThatFit(every, typed, tree);
  const placed: Placed[] = tree ? asTree(rows, sort) : rows.map((row) => ({ row, depth: 0 }));
  const known = data !== null && typed === query;        // the PC has said what fits
  const shown = known || rows.length > 0;

  return (
    <Screen title="Processes" fill top={(
      <div className={css.filters}>
        <SearchField value={q} onChange={setQ} placeholder="Search" />
        <div className={`${css.line} ${css.more}`}>
          <div className={css.grow}><Segmented label="Sorted by" value={sort} options={SORTS} onChange={setSort} /></div>
          <Button pressed={tree} kind={tree ? 'primary' : 'soft'} onClick={() => setTree(!tree)}>Tree</Button>
        </div>
      </div>
    )}>
      <div className={css.listBox} data-stale={(stale && shown) || undefined}>
        {shown && <Silent />}
        {!shown && <Unread error={error} again={again} />}
        {shown && <Trouble error={error} again={again} />}
        {!rows.length && known && (
          <Empty text={query ? `No program fits “${query}”.` : 'No program is running.'} action={query && <Button onClick={() => setQ('')}>Clear search</Button>} />
        )}
        {placed.length > 0 && (
          <VirtualList label="Programs" rowHeight={52} items={placed} keyOf={({ row }) => `${row.pid}-${row.start}`}
            render={({ row, depth }) => <ProcessRow row={row} depth={Math.min(depth, DEPTHS)} onClick={() => setPicked(row)} />} />
        )}
      </div>
      {picked && <ProcessSheet key={`${picked.pid}-${picked.start}`} first={picked} others={every} onClose={() => setPicked(null)} />}
    </Screen>
  );
}

function ProcessRow({ row, depth, onClick }: { row: ProcRow; depth: number; onClick: () => void }) {
  const where = row.container?.name ?? row.unit;
  return (
    <button type="button" className={css.item} onClick={onClick} style={{ paddingLeft: `calc(var(--edge) + ${depth} * var(--space-12))` }}>
      <span className={css.texts}>
        <span className={css.name} data-cut>
          {row.protect && <IconShieldFilled size={14} aria-label="protected" />}
          <FileName name={row.name} />
        </span>
        <span className={css.sub} data-cut><FileName name={where ? `${row.user}, ${where}` : row.user} /></span>
      </span>
      <span className={css.figures}>
        <b>{Math.round(row.cpu)} %</b>
        <span>{formatBytes(row.rss)}</span>
      </span>
    </button>
  );
}

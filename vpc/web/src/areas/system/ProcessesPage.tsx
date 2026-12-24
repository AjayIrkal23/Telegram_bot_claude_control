import { IconShieldFilled } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Empty, ErrorState, formatBytes, Loading, Screen, SearchField, Segmented, useTopic, VirtualList } from '../../core/index.ts';
import { ProcessSheet } from './ProcessSheet.tsx';
import { asTree, type Placed, type Sort } from './procTree.ts';
import css from './system.module.css';
import type { ProcRow, Procs } from './types.ts';
import { useDebounced } from './useDebounced.ts';

const SORTS = [{ v: 'cpu' as const, label: 'CPU' }, { v: 'mem' as const, label: 'Memory' }, { v: 'name' as const, label: 'Name' }];
const DEPTHS = 6;

/** The running programs, searched and sorted on the PC; a tap opens what can be done with one. */
export function ProcessesPage({ rest }: { rest: string[] }) {
  const [q, setQ] = useState(rest[0] ?? '');
  const [sort, setSort] = useState<Sort>('cpu');
  const [tree, setTree] = useState(false);
  const [picked, setPicked] = useState<ProcRow | null>(null);
  const query = useDebounced(q.trim().slice(0, 100));
  const { data, error, stale } = useTopic<Procs>('procs', { sort, q: query, tree });
  const placed: Placed[] = data ? (tree ? asTree(data.rows, sort) : data.rows.map((row) => ({ row, depth: 0 }))) : [];

  return (
    <Screen title="Processes" fill top={(
      <div className={css.filters}>
        <SearchField value={q} onChange={setQ} placeholder={data ? `Search ${data.total} programs` : 'Name, user or number'} />
        <div className={`${css.line} ${css.more}`}>
          <div className={css.grow}><Segmented label="Sorted by" value={sort} options={SORTS} onChange={setSort} /></div>
          <Button pressed={tree} kind={tree ? 'primary' : 'soft'} onClick={() => setTree(!tree)}>Tree</Button>
        </div>
      </div>
    )}>
      <div className={css.listBox} data-stale={(stale && data !== null) || undefined}>
        {!data && (error ? <ErrorState error={error} /> : <Loading />)}
        {data && !placed.length && <Empty text={query ? `No program fits “${query}”.` : 'No program is running.'} />}
        {placed.length > 0 && (
          <VirtualList label="Programs" rowHeight={52} items={placed} keyOf={({ row }) => `${row.pid}-${row.start}`}
            render={({ row, depth }) => <ProcessRow row={row} depth={Math.min(depth, DEPTHS)} onClick={() => setPicked(row)} />} />
        )}
      </div>
      {picked && <ProcessSheet key={`${picked.pid}-${picked.start}`} first={picked} onClose={() => setPicked(null)} />}
    </Screen>
  );
}

function ProcessRow({ row, depth, onClick }: { row: ProcRow; depth: number; onClick: () => void }) {
  const where = row.container?.name ?? row.unit;
  return (
    <button type="button" className={css.item} onClick={onClick} style={{ paddingLeft: `calc(var(--space-16) + ${depth} * var(--space-12))` }}>
      <span className={css.texts}>
        <span className={css.name} data-cut>
          {row.protect && <IconShieldFilled size={14} aria-label="protected" />}
          {row.name}
        </span>
        <span className={css.sub} data-cut>{where ? `${row.user}, ${where}` : row.user}</span>
      </span>
      <span className={css.figures}>
        <b>{Math.round(row.cpu)} %</b>
        <span>{formatBytes(row.rss)}</span>
      </span>
    </button>
  );
}

import { formatBytes, Loading, Row, Section, useLinkState } from '../../core/index.ts';
import { Trouble } from '../system/Trouble.tsx';
import type { Procs } from '../system/types.ts';
import { percent } from './figures.ts';
import css from './overview.module.css';
import { useAsked } from './useAsked.ts';
import { useOpen } from './useOpen.ts';

/** The programs that use the most of one thing; a tap looks for the program on the page Processes. `brief`: without whose it is. */
export function TopList({ by, most = 10, brief = false }: { by: 'cpu' | 'mem'; most?: number; brief?: boolean }) {
  const open = useOpen();
  const { state } = useLinkState();
  const { data, error, stale, again } = useAsked<Procs>('procs', { sort: by, top: most });
  const trouble = error?.code === 'locked' ? null : error;       // the page says that already, with its button
  const rows = data?.rows ?? [];
  if (!data && state === 'offline') return null;                 // the page says that nothing comes
  return (
    <Section title={by === 'cpu' ? 'Busiest programs' : 'Programs with the most memory'} note={by === 'cpu' && !brief && rows.length > 0 ? '100 % is one core.' : undefined}>
      <Trouble error={trouble} again={again} />
      <div className={css.old} data-stale={(stale && data !== null) || undefined}>
        {rows.map((row) => (
          <Row key={`${row.pid}-${row.start}`} title={row.name} note={brief ? undefined : row.user} value={by === 'cpu' ? percent(row.cpu) : formatBytes(row.rss)}
            onClick={open(['settings', 'processes', row.name])} />
        ))}
        {!rows.length && !trouble && (data ? <Row title="No program is running." /> : error ? <Row title="—" /> : <Loading />)}
      </div>
    </Section>
  );
}

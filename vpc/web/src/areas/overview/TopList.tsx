import { formatBytes, go, Row, Section, usePc, useTopic } from '../../core/index.ts';
import type { Procs } from '../system/types.ts';
import { percent } from './figures.ts';

/** The ten programs that use the most of one thing; a tap finds the program on the page Processes. */
export function TopList({ by }: { by: 'cpu' | 'mem' }) {
  const pc = usePc();
  const { data } = useTopic<Procs>('procs', { sort: by, top: 10 });
  return (
    <Section title={by === 'cpu' ? 'Busiest programs' : 'Programs with the most memory'}>
      {(data?.rows ?? []).map((row) => (
        <Row key={`${row.pid}-${row.start}`} title={row.name} note={row.user} value={by === 'cpu' ? percent(row.cpu) : formatBytes(row.rss)}
          onClick={() => go([pc.name, 'settings', 'processes', String(row.pid)])} />
      ))}
      {!data && <Row title="—" />}
    </Section>
  );
}

import { ErrorState, formatBytes, Loading, Row, Screen, Section, useTopic } from '../../core/index.ts';
import type { Live } from '../system/types.ts';
import { Chart } from './Chart.tsx';
import { percent, usedOf } from './figures.ts';
import { useHistory } from './history.ts';
import { TopList } from './TopList.tsx';

export function MemoryPage() {
  const { data, error, stale } = useTopic<Live>('live');
  const values = useHistory(data, stale, (l) => (100 * l.mem.used) / l.mem.total);
  return (
    <Screen title="Memory">
      {!data && (error ? <ErrorState error={error} /> : <Loading shape="block" />)}
      {data && (
        <>
          <Section><Chart values={values} label="Memory" /></Section>
          <Section>
            <Row title="Used" value={usedOf(data.mem.used, data.mem.total)} />
            <Row title="Available" value={formatBytes(data.mem.total - data.mem.used)} />
            <Row title="Swap" value={data.mem.swap_total ? usedOf(data.mem.swap_used, data.mem.swap_total) : 'none'} />
            <Row title="Waiting for memory" note="How much of the last 10 s programs stood still for it" value={percent(data.mem.pressure)} />
          </Section>
        </>
      )}
      <TopList by="mem" />
    </Screen>
  );
}

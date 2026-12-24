import { Empty, ErrorState, formatBytes, Loading, Meter, Row, Screen, Section, usePc, useTopic } from '../../core/index.ts';
import type { Gpu, Live } from '../system/types.ts';
import { degrees, percent, usedOf } from './figures.ts';
import css from './overview.module.css';

export function GpuPage() {
  const pc = usePc();
  const { data, error } = useTopic<Live>('live');
  return (
    <Screen title="Graphics">
      {!data && (error ? <ErrorState error={error} /> : <Loading shape="block" />)}
      {data && !data.gpu.length && <Empty text={`No graphics unit of ${pc.name} reports figures.`} />}
      {data?.gpu.map((gpu, i) => <Card key={`${gpu.name}-${i}`} gpu={gpu} />)}
    </Screen>
  );
}

function Card({ gpu }: { gpu: Gpu }) {
  const memory = gpu.mem_used !== null && gpu.mem_total ? (100 * gpu.mem_used) / gpu.mem_total : null;
  return (
    <>
      <Section title={gpu.name}>
        <Row title="Busy" value={percent(gpu.util)} />
        <div className={css.meter}><Meter value={gpu.util} label={`${gpu.name} busy`} /></div>
        <Row title="Memory" value={gpu.mem_used !== null && gpu.mem_total !== null ? usedOf(gpu.mem_used, gpu.mem_total) : '—'} />
        <div className={css.meter}><Meter value={memory} label={`${gpu.name} memory`} /></div>
        <Row title="Temperature" value={degrees(gpu.temp_c)} />
        <Row title="Power" value={gpu.watts === null ? '—' : `${Math.round(gpu.watts)} W`} />
        {gpu.fan_pct !== null && <Row title="Fan" value={percent(gpu.fan_pct)} />}
      </Section>
      {gpu.procs && (
        <Section title="Programs on it">
          {gpu.procs.map((proc) => <Row key={proc.pid} title={proc.name} note={`pid ${proc.pid}`} value={proc.mem === null ? '—' : formatBytes(proc.mem)} />)}
          {!gpu.procs.length && <Row title="No program uses it." />}
        </Section>
      )}
    </>
  );
}

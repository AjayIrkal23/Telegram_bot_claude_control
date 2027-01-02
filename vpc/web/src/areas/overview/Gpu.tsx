import { Empty, formatBytes, Meter, Row, Screen, Section, usePc } from '../../core/index.ts';
import { Trouble } from '../system/Trouble.tsx';
import type { Gpu, Live } from '../system/types.ts';
import { degrees, percent, usedOf } from './figures.ts';
import css from './overview.module.css';
import { Silent } from './Silent.tsx';
import { Unread } from './Unread.tsx';
import { useAsked } from './useAsked.ts';

export function GpuPage() {
  const pc = usePc();
  const { data, error, stale, again } = useAsked<Live>('live');
  return (
    <Screen title="Graphics" wide>
      {data && <Silent />}
      {!data && <Unread error={error} again={again} />}
      {data && <Trouble error={error} again={again} />}
      {data && (
        <div className={css.old} data-stale={stale || undefined}>
          {!data.gpu.length && <Empty text={`No graphics unit of ${pc.name} reports figures.`} />}
          <div className={css.cards}>{data.gpu.map((gpu, i) => <div key={`${gpu.name}-${i}`}><Card gpu={gpu} /></div>)}</div>
        </div>
      )}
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

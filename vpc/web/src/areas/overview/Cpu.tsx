import { ErrorState, Loading, Row, Screen, Section, useTopic } from '../../core/index.ts';
import type { Live } from '../system/types.ts';
import { Chart } from './Chart.tsx';
import { degrees, percent } from './figures.ts';
import { useHistory } from './history.ts';
import css from './overview.module.css';
import { TopList } from './TopList.tsx';

export function CpuPage() {
  const { data, error, stale } = useTopic<Live>('live');
  const values = useHistory(data, stale, (l) => l.cpu.pct);
  return (
    <Screen title="CPU">
      {!data && (error ? <ErrorState error={error} /> : <Loading shape="block" />)}
      {data && (
        <>
          <Section><Chart values={values} label="CPU" /></Section>
          <Section title="Cores">
            <div className={css.cores} role="list">
              {data.cpu.cores.map((pct, i) => (
                <span key={i} role="listitem" aria-label={`Core ${i + 1}: ${percent(pct)}`} title={`Core ${i + 1}: ${percent(pct)}`}>
                  <i style={{ height: `${pct}%` }} data-high={pct > 90 || undefined} />
                </span>
              ))}
            </div>
          </Section>
          <Section>
            <Row title="Load" note="1, 5 and 15 minutes" value={data.cpu.load.map((v) => v.toFixed(1)).join(', ')} />
            <Row title="Frequency" value={data.cpu.mhz === null ? '—' : `${(data.cpu.mhz / 1000).toFixed(1)} GHz`} />
            <Row title="Temperature" value={degrees(data.cpu.temp_c)} />
          </Section>
        </>
      )}
      <TopList by="cpu" />
    </Screen>
  );
}

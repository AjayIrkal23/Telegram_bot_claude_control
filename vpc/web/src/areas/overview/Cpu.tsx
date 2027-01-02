import { useMemo, type CSSProperties } from 'react';
import { Row, Screen, Section, usePc } from '../../core/index.ts';
import { Trouble } from '../system/Trouble.tsx';
import type { Live } from '../system/types.ts';
import { Chart } from './Chart.tsx';
import { degrees, percent } from './figures.ts';
import { useMinute } from './history.ts';
import css from './overview.module.css';
import { Silent } from './Silent.tsx';
import { TopList } from './TopList.tsx';
import { Unread } from './Unread.tsx';
import { useAsked } from './useAsked.ts';

export function CpuPage() {
  const pc = usePc();
  const { data, error, stale, again } = useAsked<Live>('live');
  const minute = useMinute(pc.name, data, stale);
  const values = useMemo(() => minute.map(({ cpu }) => cpu.pct), [minute]);
  return (
    <Screen title="CPU" wide>
      {data && <Silent />}
      <div className={css.pair}>
        <div>
          {!data && <Unread error={error} again={again} />}
          {data && (
            <>
              {/* Above the old values, not among them: its button keeps its ink. */}
              <Trouble error={error} again={again} />
              <div className={css.old} data-stale={stale || undefined}>
                <Section><Chart values={values} known={data.cpu.pct} label="CPU" old={stale} /></Section>
                <Section title="Cores"><Cores cores={data.cpu.cores} /></Section>
                <Section>
                  <Row title="Load" note="1, 5 and 15 minutes" value={data.cpu.load.map((v) => v.toFixed(1)).join(', ')} />
                  <Row title="Frequency" value={data.cpu.mhz === null ? '—' : `${(data.cpu.mhz / 1000).toFixed(1)} GHz`} />
                  <Row title="Temperature" value={degrees(data.cpu.temp_c)} />
                </Section>
              </div>
            </>
          )}
        </div>
        <TopList by="cpu" />
      </div>
    </Screen>
  );
}

/** What a phone shows side by side. */
const IN_A_ROW = 32;

/** One bar for each core, in rows of the same length, so that the bars of 64 cores stand below each other. */
function Cores({ cores }: { cores: number[] }) {
  const across = Math.ceil(cores.length / Math.ceil(cores.length / IN_A_ROW)) || 1;
  return (
    <div className={css.cores} role="list" style={{ '--across': across } as CSSProperties}>
      {cores.map((pct, i) => (
        <span key={i} role="listitem" aria-label={`Core ${i + 1}: ${percent(pct)}`} title={`Core ${i + 1}: ${percent(pct)}`}>
          <i style={{ height: `${pct}%` }} />
        </span>
      ))}
    </div>
  );
}

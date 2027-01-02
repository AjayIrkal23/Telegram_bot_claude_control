import { useMemo } from 'react';
import { formatBytes, Row, Screen, Section, usePc } from '../../core/index.ts';
import { Trouble } from '../system/Trouble.tsx';
import type { Live } from '../system/types.ts';
import { Chart } from './Chart.tsx';
import { percent, usedOf } from './figures.ts';
import { useMinute } from './history.ts';
import css from './overview.module.css';
import { Silent } from './Silent.tsx';
import { TopList } from './TopList.tsx';
import { Unread } from './Unread.tsx';
import { useAsked } from './useAsked.ts';

export function MemoryPage() {
  const pc = usePc();
  const { data, error, stale, again } = useAsked<Live>('live');
  const minute = useMinute(pc.name, data, stale);
  const values = useMemo(() => minute.map(({ mem }) => (100 * mem.used) / mem.total), [minute]);
  return (
    <Screen title="Memory" wide>
      {data && <Silent />}
      <div className={css.pair}>
        <div>
          {!data && <Unread error={error} again={again} />}
          {data && (
            <>
              <Trouble error={error} again={again} />
              <div className={css.old} data-stale={stale || undefined}>
                <Section><Chart values={values} known={(100 * data.mem.used) / data.mem.total} label="Memory" old={stale} /></Section>
                <Section>
                  <Row title="Used" value={usedOf(data.mem.used, data.mem.total)} />
                  <Row title="Available" value={formatBytes(data.mem.total - data.mem.used)} />
                  <Row title="Swap" value={data.mem.swap_total ? usedOf(data.mem.swap_used, data.mem.swap_total) : 'none'} />
                  <Row title="Programs waiting for memory" note="Part of the last 10 s" value={percent(data.mem.pressure)} />
                </Section>
              </div>
            </>
          )}
        </div>
        <TopList by="mem" />
      </div>
    </Screen>
  );
}

import { useState } from 'react';
import { Empty, ErrorState, Loading, useTopic, VirtualList } from '../../core/index.ts';
import type { Scope, StateFilter } from './ServicesPage.tsx';
import { ServiceSheet } from './ServiceSheet.tsx';
import css from './system.module.css';
import type { ServiceRow, Services } from './types.ts';

/** The words for a state: a filled dot runs, a hollow one does not. */
export function stateWord({ active, sub }: Pick<ServiceRow, 'active' | 'sub'>): string {
  if (active === 'failed') return 'failed';
  if (active === 'active') return sub === 'exited' ? 'done' : 'running';
  if (active === 'activating' || active === 'reloading') return 'starting';
  return 'stopped';
}

const short = (unit: string) => unit.replace(/\.service$/, '');

export function ServiceList({ scope, q, state }: { scope: Scope; q: string; state: StateFilter }) {
  const [picked, setPicked] = useState<string | null>(null);
  const { data, error, stale } = useTopic<Services>('services', state ? { scope, q, state } : { scope, q });
  const rows = data?.rows ?? [];
  const found = rows.find((row) => row.unit === picked);
  return (
    <div className={css.listBox} data-stale={(stale && data !== null) || undefined}>
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && !rows.length && <Empty text={q || state ? 'No service fits.' : 'There are no services.'} />}
      {rows.length > 0 && (
        <VirtualList label="Services" rowHeight={52} items={rows} keyOf={(row) => row.unit} render={(row) => (
          <button type="button" className={css.item} onClick={() => setPicked(row.unit)}>
            <span className={css.texts}>
              <span className={css.name} data-cut>{short(row.unit)}</span>
              <span className={css.sub} data-cut>{row.desc || row.unit}</span>
            </span>
            <span className={css.figures} data-failed={row.active === 'failed' || undefined}>
              <b><span className={css.dot} data-on={row.active === 'active' || undefined} aria-hidden="true" />{stateWord(row)}</b>
              <span>{row.enabled}</span>
            </span>
          </button>
        )} />
      )}
      {found && <ServiceSheet key={found.unit} row={found} scope={scope} onClose={() => setPicked(null)} />}
    </div>
  );
}

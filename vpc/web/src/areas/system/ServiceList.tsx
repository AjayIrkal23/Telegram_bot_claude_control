import { useState } from 'react';
import { Button, Empty, VirtualList } from '../../core/index.ts';
import { FileName } from '../../core/kit/FileName.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Silent } from '../overview/Silent.tsx';
import { serviceFits } from './fits.ts';
import type { Scope, StateFilter } from './ServicesPage.tsx';
import { ServiceSheet } from './ServiceSheet.tsx';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { ServiceRow, Services } from './types.ts';
import { useDebounced } from './useDebounced.ts';
import { useKept } from './useKept.ts';

/** The words for a state: a filled dot runs, a hollow one does not. */
export function stateWord({ active, sub }: Pick<ServiceRow, 'active' | 'sub'>): string {
  if (active === 'failed') return 'failed';
  if (active === 'active') return sub === 'exited' ? 'done' : 'running';
  if (active === 'activating' || active === 'reloading') return 'starting';
  if (active === 'deactivating') return 'stopping';
  return 'stopped';
}

const short = (unit: string) => unit.replace(/\.service$/, '');

/** `typed`: what stands in the search field; the PC is asked for it when he pauses. */
type Props = { scope: Scope; typed: string; state: StateFilter; onShowAll: () => void };

export function ServiceList({ scope, typed, state, onShowAll }: Props) {
  const [picked, setPicked] = useState<ServiceRow | null>(null);
  const q = useDebounced(typed);
  const { data, error, stale, again } = useAsked<Services>('services', state ? { scope, q, state } : { scope, q });
  // While he types the last list stays, greyed and narrowed to what he asks for, until the PC has the next one.
  const rows = (useKept(data, error)?.rows ?? []).filter((row) => serviceFits(row, typed, state));
  const known = data !== null && typed === q;            // the PC has said what fits
  const shown = known || rows.length > 0;
  return (
    <div className={css.listBox} data-stale={(stale && shown) || undefined}>
      {shown && <Silent />}
      {!shown && <Unread error={error} again={again} />}
      {shown && <Trouble error={error} again={again} />}
      {known && !rows.length && (
        <Empty text={q || state ? 'No service fits.' : 'There are no services.'} action={(q || state) && <Button onClick={onShowAll}>Show all</Button>} />
      )}
      {rows.length > 0 && (
        <VirtualList label="Services" rowHeight={52} items={rows} keyOf={(row) => row.unit} render={(row) => (
          <button type="button" className={css.item} onClick={() => setPicked(row)}>
            <span className={css.texts}>
              <span className={css.name} data-cut><FileName name={short(row.unit)} /></span>
              <span className={css.sub} data-cut>{row.desc || <FileName name={row.unit} />}</span>
            </span>
            <span className={css.figures} data-failed={row.active === 'failed' || undefined}>
              <b><span className={css.dot} data-on={row.active === 'active' || undefined} aria-hidden="true" />{stateWord(row)}</b>
              <span>{row.enabled}</span>
            </span>
          </button>
        )} />
      )}
      {picked && <ServiceSheet key={picked.unit} first={picked} scope={scope} onClose={() => setPicked(null)} />}
    </div>
  );
}

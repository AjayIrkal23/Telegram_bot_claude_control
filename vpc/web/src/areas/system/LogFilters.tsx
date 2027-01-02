import { useState } from 'react';
import { Row, SearchField, Section, Segmented, Sheet } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { serviceFits } from './fits.ts';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { Services } from './types.ts';
import { useDebounced } from './useDebounced.ts';
import { useKept } from './useKept.ts';

export type Boot = 0 | -1;
const BOOTS = [{ v: '0' as const, label: 'This boot' }, { v: '-1' as const, label: 'The one before' }];

type Props = {
  open: boolean; onClose: () => void; boot: Boot; onBoot: (boot: Boot) => void; unit: string | null; onUnit: (unit: string | null) => void;
};

/** Which boot and which service. The list of units is searched on the PC and read only while this is open. */
export function LogFilters({ open, onClose, boot, onBoot, unit, onUnit }: Props) {
  const [q, setQ] = useState('');
  const typed = q.trim().slice(0, 100);
  const query = useDebounced(typed);
  const { data, error, again } = useAsked<Services>('services', { scope: 'system', q: query }, { pause: !open });
  const services = useKept(data, error);
  const units = services?.rows.filter((row) => serviceFits(row, typed)).map((row) => row.unit) ?? [];
  // A service of the user is not in this list; the one that is chosen stands there all the same, or nothing would look chosen.
  if (services && unit && !typed && !units.includes(unit)) units.unshift(unit);
  const pick = (next: string | null) => () => { onUnit(next); onClose(); };
  return (
    <Sheet open={open} onClose={onClose} title="Which lines">
      <div className={css.filters}>
        <Segmented label="Which boot" value={boot === 0 ? '0' : '-1'} options={BOOTS} onChange={(value) => onBoot(value === '0' ? 0 : -1)} />
        <SearchField value={q} onChange={setQ} placeholder="Find a service" />
      </div>
      {services && <Trouble error={error} again={again} />}
      <div className={css.block}>
        <Section>
          <Row title="All services" selected={unit === null} onClick={pick(null)} />
          {units.map((one) => <Row key={one} title={one} selected={one === unit} onClick={one === unit ? onClose : pick(one)} />)}
          {data && typed === query && !units.length && <Row title="No service fits." />}
        </Section>
      </div>
      {!services && <Unread error={error} again={again} />}
    </Sheet>
  );
}

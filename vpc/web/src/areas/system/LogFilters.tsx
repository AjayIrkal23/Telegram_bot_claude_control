import { useState } from 'react';
import { Row, SearchField, Section, Segmented, Sheet, useTopic } from '../../core/index.ts';
import css from './system.module.css';
import type { Services } from './types.ts';

const SHOWN = 40;

export type Boot = 0 | -1;
const BOOTS = [{ v: '0' as const, label: 'This boot' }, { v: '-1' as const, label: 'The one before' }];

type Props = {
  open: boolean; onClose: () => void; boot: Boot; onBoot: (boot: Boot) => void; unit: string | null; onUnit: (unit: string | null) => void;
};

/** Which boot and which service. The list of units is read only while this is open. */
export function LogFilters({ open, onClose, boot, onBoot, unit, onUnit }: Props) {
  const [q, setQ] = useState('');
  const { data } = useTopic<Services>('services', { scope: 'system' }, { pause: !open });
  const needle = q.trim().toLowerCase();
  const found = (data?.rows ?? []).filter((row) => row.unit.toLowerCase().includes(needle)).slice(0, SHOWN);
  const pick = (next: string | null) => () => { onUnit(next); onClose(); };
  return (
    <Sheet open={open} onClose={onClose} title="Which lines">
      <div className={css.filters}>
        <Segmented label="Which boot" value={boot === 0 ? '0' : '-1'} options={BOOTS} onChange={(value) => onBoot(value === '0' ? 0 : -1)} />
        <SearchField value={q} onChange={setQ} placeholder="Find a service" />
      </div>
      <Section>
        <Row title="All services" selected={unit === null} onClick={pick(null)} />
        {found.map((row) => <Row key={row.unit} title={row.unit} selected={row.unit === unit} onClick={pick(row.unit)} />)}
      </Section>
    </Sheet>
  );
}

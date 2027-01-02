import { IconAdjustmentsHorizontal } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Row, Screen, SearchField, Section, Segmented, Sheet, useSession } from '../../core/index.ts';
import { Pm2Tab } from './Pm2Tab.tsx';
import { ServiceList } from './ServiceList.tsx';
import css from './system.module.css';
import { TimersTab } from './TimersTab.tsx';

export type Scope = 'system' | 'user';
export type StateFilter = '' | 'active' | 'failed' | 'inactive';
type Tab = 'services' | 'timers' | 'pm2';

const SCOPES = [{ v: 'system' as const, label: 'System' }, { v: 'user' as const, label: 'User' }];
const STATES = [
  { v: '' as const, label: 'All' }, { v: 'active' as const, label: 'Running' }, { v: 'failed' as const, label: 'Failed' }, { v: 'inactive' as const, label: 'Stopped' },
];

/** Services, timers and the programs of pm2 (where it runs). */
export function ServicesPage() {
  const { caps } = useSession();
  const [tab, setTab] = useState<Tab>('services');
  const [scope, setScope] = useState<Scope>('system');
  const [state, setState] = useState<StateFilter>('');
  const [q, setQ] = useState('');
  const [filters, setFilters] = useState(false);
  const tabs: { v: Tab; label: string }[] = [
    { v: 'services', label: 'Services' }, { v: 'timers', label: 'Timers' }, ...(caps.pm2 ? [{ v: 'pm2' as const, label: 'pm2' }] : []),
  ];
  const chosen = [scope === 'user' && 'User', state && STATES.find((one) => one.v === state)!.label].filter(Boolean);

  return (
    <Screen title="Services" fill top={(
      <div className={css.filters}>
        <div className={css.more}><Segmented label="What to show" value={tab} options={tabs} onChange={setTab} /></div>
        {tab === 'services' && (
          <div className={css.line}>
            <div className={css.grow}><SearchField value={q} onChange={setQ} placeholder="Search" /></div>
            <Button icon={IconAdjustmentsHorizontal} onClick={() => setFilters(true)}>{chosen.length ? chosen.join(', ') : 'Filter'}</Button>
          </div>
        )}
      </div>
    )}>
      {/* A list of its own for each scope: a row that stays on view for a moment must not act on the other systemd. */}
      {tab === 'services' && <ServiceList key={scope} scope={scope} typed={q.trim().slice(0, 100)} state={state} onShowAll={() => { setQ(''); setState(''); }} />}
      {tab === 'timers' && <TimersTab />}
      {tab === 'pm2' && <Pm2Tab />}
      <Sheet open={filters} onClose={() => setFilters(false)} title="Which services">
        <Segmented label="Whose services" value={scope} options={SCOPES} onChange={setScope} />
        <div className={css.block}>
          <Section title="State">
            {STATES.map((one) => <Row key={one.v} title={one.label} selected={state === one.v} onClick={() => setState(one.v)} />)}
          </Section>
        </div>
      </Sheet>
    </Screen>
  );
}

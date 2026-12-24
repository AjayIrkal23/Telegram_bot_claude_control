import { IconRefresh } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { Badge, Button, ErrorState, formatAgo, Loading, Row, Screen, Section, useAct, usePc, useSession, useTopic, type Job } from '../../core/index.ts';
import { JobCard } from './JobCard.tsx';
import { ProgramSheet } from './ProgramSheet.tsx';
import { SimulateSheet } from './SimulateSheet.tsx';
import { OtherUpdates } from './OtherUpdates.tsx';
import css from './system.module.css';
import type { AptRow, Updates } from './types.ts';
import { WORDS } from './words.ts';

const NAMED = 6;

function due(names: string[]): string {
  const more = names.length - NAMED;
  return `Restart due: ${names.slice(0, NAMED).join(', ')}${more > 0 ? ` and ${more} more` : ''}`;
}

/** apt, snaps and firmware: what waits, a dry run before every change, and the job that runs. */
export function UpdatesPage() {
  const pc = usePc();
  const act = useAct();
  const { unlocked, switches } = useSession();
  const listOnly = switches.updates === 'list_only';
  const [turn, setTurn] = useState(0);
  const { data, error, stale } = useTopic<Updates>('updates', { turn });
  const jobs = useTopic<{ rows: Job[] }>('jobs', {}, { pause: !unlocked });
  const [chosen, setChosen] = useState<string[]>([]);
  const [sheet, setSheet] = useState<'upgrade' | 'install' | 'remove' | null>(null);
  // The newest package job, while it runs or when it failed: an old failure hides once a later job went well.
  const latest = jobs.data?.rows.find((one) => one.kind.startsWith('pkg.'));
  const job = latest && (latest.state === 'running' || latest.state === 'failed') ? latest : undefined;
  const running = job?.state === 'running' ? job.id : null;

  // A job that ends changes what waits: read it again.
  const before = useRef<string | null>(null);
  useEffect(() => {
    if (before.current && !running) { setTurn((n) => n + 1); setChosen([]); }
    before.current = running;
  }, [running]);

  const toggle = (name: string) => setChosen((names) => (names.includes(name) ? names.filter((one) => one !== name) : [...names, name]));
  const apt = data ? [...data.apt].sort((a: AptRow, b: AptRow) => Number(b.security) - Number(a.security)) : [];

  return (
    <Screen title="Updates"
      actions={!listOnly && <Button icon={IconRefresh} onClick={() => act('pkg.apt.refresh')}>Check now</Button>}
      bottom={!listOnly && apt.length > 0 && !running ? (
        <Button kind="primary" wide onClick={() => setSheet('upgrade')}>{chosen.length ? `Upgrade ${chosen.length} chosen` : 'Upgrade all'}</Button>
      ) : undefined}>
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {listOnly && <p className={css.why}>This PC only lists updates.</p>}
      {job && <JobCard job={job} />}
      {data && (
        <div data-stale={stale || undefined}>
          {data.reboot_required.length > 0 && <Section><Row title={due(data.reboot_required)} /></Section>}
          <OtherUpdates data={data} listOnly={listOnly} onChanged={() => setTurn((n) => n + 1)} />
          {!listOnly && (
            <Section title="A program">
              <Row title="Install a program" onClick={() => setSheet('install')} />
              <Row title="Remove a program" onClick={() => setSheet('remove')} />
            </Section>
          )}
          <Section title={`${WORDS.programs}: ${apt.length}`} note={data.listed_at ? `Checked ${formatAgo(data.listed_at)}` : undefined}>
            {apt.map((row) => (
              <Row key={row.name} title={row.name} note={row.from ? `${row.from} to ${row.to}` : `new, ${row.to}`}
                selected={chosen.includes(row.name)} onClick={listOnly ? undefined : () => toggle(row.name)}
                value={row.security ? <Badge tone="danger">security</Badge> : undefined} />
            ))}
            {!apt.length && <Row title="Everything is up to date." />}
          </Section>
        </div>
      )}
      {sheet === 'upgrade' && <SimulateSheet names={chosen.length ? chosen : undefined} onClose={() => setSheet(null)} />}
      {(sheet === 'install' || sheet === 'remove') && <ProgramSheet op={sheet} onClose={() => setSheet(null)} />}
      {pc.shared && data && <p className={css.note}>Others work on {pc.name}: look at the list before an upgrade.</p>}
    </Screen>
  );
}

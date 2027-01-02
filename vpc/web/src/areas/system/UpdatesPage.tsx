import { IconRefresh } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { Button, formatAgo, Row, Screen, Section, useAct, usePc, useSession, useTopic, type Job } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { AptList } from './AptList.tsx';
import { AptWorks } from './AptWorks.tsx';
import { JobCard } from './JobCard.tsx';
import { AutomaticUpdates, OtherUpdates } from './OtherUpdates.tsx';
import { ProgramSheet } from './ProgramSheet.tsx';
import { SimulateSheet } from './SimulateSheet.tsx';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { AptRow, Updates } from './types.ts';
import own from './updates.module.css';
import { useReread } from './useReread.ts';

const NAMED = 6;

function due(names: string[]): string {
  const more = names.length - NAMED;
  return `Restart due: ${names.slice(0, NAMED).join(', ')}${more > 0 ? ` and ${more} more` : ''}`;
}

/** apt, snaps and firmware: what waits, a dry run before every change, and the job that runs. */
export function UpdatesPage() {
  const pc = usePc();
  const act = useAct();
  const { state, unlocked, switches, actions } = useSession();
  const listOnly = switches.updates === 'list_only';
  const { data, error, stale, reload } = useReread<Updates>('updates');
  const jobs = useTopic<{ rows: Job[] }>('jobs', {}, { pause: !unlocked });
  const [chosen, setChosen] = useState<string[]>([]);
  const [upgrade, setUpgrade] = useState<{ names?: string[] } | null>(null);          // as chosen when the sheet was opened
  const [program, setProgram] = useState<'install' | 'remove' | null>(null);
  const packages = jobs.data?.rows.filter((one) => one.kind.startsWith('pkg.')) ?? [];
  const running = packages.some((one) => one.state === 'running');
  // Every package job that runs, and the newest one when it failed: an old failure hides once a later job went well.
  const cards = packages.filter((one, index) => one.state === 'running' || (index === 0 && one.state === 'failed'));

  // A job that ends changes what waits: read it again. Also one that was over before the page heard that it ran.
  const ended = jobs.data ? packages.filter((one) => one.state !== 'running').map((one) => one.id).join() : null;
  const seen = useRef(ended);
  useEffect(() => {
    if (ended === null) return;
    if (seen.current !== null && seen.current !== ended) { reload(); setChosen([]); }
    seen.current = ended;
  }, [ended, reload]);

  const toggle = (name: string) => setChosen((names) => (names.includes(name) ? names.filter((one) => one !== name) : [...names, name]));
  const apt = data ? [...data.apt].sort((a: AptRow, b: AptRow) => Number(b.security) - Number(a.security)) : [];
  const picked = chosen.filter((name) => apt.some((row) => row.name === name));     // one may be gone after a new check
  const can = (id: string) => !listOnly && actions.has(id);
  const away = state === 'offline';                         // said above; nothing here can be started
  const busy = running ? 'Another change runs' : null;
  const looks = stale && !error && (state === 'ready' || state === 'locked');
  const note = data ? [
    looks ? 'Looking again, this can take half a minute.' : data.listed_at ? `Checked ${formatAgo(data.listed_at)}.` : '',
    pc.shared ? `Others work on ${pc.name}: look at the list before an upgrade.` : '',
  ].filter(Boolean).join(' ') : '';

  return (
    <Screen title="Updates"
      actions={unlocked && can('pkg.apt.refresh') && <Button icon={IconRefresh} disabled={running || away} onClick={() => act('pkg.apt.refresh')}>Check now</Button>}
      bottom={can('pkg.apt.upgrade') && apt.length > 0 && !running ? (
        <Button kind="primary" wide disabled={away} className={own.column} onClick={() => setUpgrade({ names: picked.length ? picked : undefined })}>
          {picked.length ? `Upgrade ${picked.length} chosen` : 'Upgrade all'}
        </Button>
      ) : undefined}>
      {data && <Silent />}
      {!data && (error || state === 'offline' ? <Unread error={error} again={reload} /> : <AptWorks>{`Looking for updates on ${pc.name}. This can take half a minute.`}</AptWorks>)}
      {data && <Trouble error={error} again={reload} />}
      {listOnly && <p className={css.why}>This PC only lists updates.</p>}
      <div className={own.jobs}>{cards.map((job) => <JobCard key={job.id} job={job} />)}</div>
      {data && (
        <div className={css.stale} data-stale={stale || undefined}>
          {data.reboot_required.length > 0 && <Section><Row title={due(data.reboot_required)} /></Section>}
          <AptList rows={apt} picked={picked} onToggle={can('pkg.apt.upgrade') && !running && !away ? toggle : undefined} note={note}
            empty={data.snap.length || data.firmware.length ? 'Nothing new here.' : 'Everything is up to date.'} />
          <OtherUpdates data={data} listOnly={listOnly} busy={running || away} />
          {(can('pkg.apt.install') || can('pkg.apt.remove')) && (
            <Section title="A program">
              {can('pkg.apt.install') && <Row title="Install a program" absent={busy} onClick={away ? undefined : () => setProgram('install')} />}
              {can('pkg.apt.remove') && <Row title="Remove a program" absent={busy} onClick={away ? undefined : () => setProgram('remove')} />}
            </Section>
          )}
          <AutomaticUpdates data={data} listOnly={listOnly} away={away} onChanged={reload} />
        </div>
      )}
      {upgrade && <SimulateSheet names={upgrade.names} onClose={() => setUpgrade(null)} />}
      {program && <ProgramSheet op={program} onClose={() => setProgram(null)} />}
    </Screen>
  );
}

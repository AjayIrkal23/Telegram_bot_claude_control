import type { CSSProperties } from 'react';
import { useAct } from '../act/useAct.ts';
import { Button } from '../kit/Button.tsx';
import { Row, Section } from '../kit/Rows.tsx';
import { Screen } from '../kit/Screen.tsx';
import { Empty, ErrorState, Loading } from '../kit/States.tsx';
import { formatTime, formatWhen } from '../lib/format.ts';
import { useLinkState, useSession, useTopicState } from '../state/hooks.ts';
import type { AuditRow } from '../types/devices.ts';
import type { Job } from '../types/wire.ts';
import { auditText } from './auditText.ts';
import css from './pages.module.css';
import { useAudit } from './useAudit.ts';

const PAGE = 100;

/** What was done to this PC, newest first, and what it is working on. */
export function Activity() {
  return (
    <Screen title="Activity">
      <Jobs />
      <Log />
    </Screen>
  );
}

function Jobs() {
  const { unlocked, jobs: running } = useLinkState();
  const { data } = useTopicState('jobs', {}, { pause: !unlocked });
  const act = useAct();
  const listed = (data as { rows: Job[] } | null)?.rows ?? [];
  // What he tapped on Home or above the tabs led here to be seen and stopped: it stands here at once, not only when the list has come.
  const jobs = [...listed, ...running.filter(({ id }) => !listed.some((job) => job.id === id))].sort((a, b) => b.started - a.started);
  if (!unlocked || !jobs.length) return null;          // what was read before the lock is still in the topic
  const says = (job: Job) => ({
    running: job.line || 'Running', done: 'Finished', failed: job.line || 'Did not work', cancelled: 'Stopped',
  })[job.state];
  return (
    <Section title="Jobs">
      {jobs.map((job) => (
        <div key={job.id} className={css.job}>
          <div className={css.jobTop}>
            <div><p>{job.title}</p><p>{says(job)} · {formatWhen(job.started)}</p></div>
            {job.state === 'running' && (
              <Button onClick={() => act(job.root ? 'job.cancel_root' : 'job.cancel', { id: job.id }, { vars: { title: job.title } })}>Cancel</Button>
            )}
          </div>
          {job.state === 'running' && job.progress !== null && (
            <div className={css.progress} role="progressbar" aria-label={job.title} aria-valuenow={Math.round(job.progress * 100)}>
              <i style={{ '--done': `${job.progress * 100}%` } as CSSProperties} />
            </div>
          )}
        </div>
      ))}
    </Section>
  );
}

function Line({ row }: { row: AuditRow }) {
  const { actions } = useSession();
  const { title, what, failed } = auditText(row, actions);
  return <Row title={title} note={[what, row.label].filter(Boolean).join(' · ') || undefined} danger={failed} value={formatTime(row.ts)} />;
}

function Log() {
  const { rows, more, error, read } = useAudit(PAGE, true, false);
  if (error && !rows) return <ErrorState error={error} onRetry={() => void read()} />;
  if (!rows) return <Loading count={8} onRetry={() => void read()} />;
  if (!rows.length) return <Empty text="Nothing was done here yet." />;
  return (
    <>
      {byDay(rows).map(([day, lines]) => (
        <section key={day} aria-label={day}>
          <h2 className={css.day}>{day}</h2>
          <Section>{lines.map((row) => <Line key={row.seq} row={row} />)}</Section>
        </section>
      ))}
      {more && (
        <div className={css.more}>
          {error && <p role="alert">{error.msg || 'The earlier lines could not be read.'}</p>}
          <Button onClick={() => read(rows.at(-1)!.seq)}>Show earlier</Button>
        </div>
      )}
    </>
  );
}

function byDay(rows: AuditRow[]): [string, AuditRow[]][] {
  const days = new Map<string, AuditRow[]>();
  const today = new Date().toDateString();
  const yesterday = new Date(Date.now() - 86_400_000).toDateString();
  for (const row of rows) {
    const date = new Date(row.ts * 1000);
    const day = date.toDateString() === today ? 'Today' : date.toDateString() === yesterday ? 'Yesterday'
      : date.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
    days.set(day, [...(days.get(day) ?? []), row]);
  }
  return [...days];
}

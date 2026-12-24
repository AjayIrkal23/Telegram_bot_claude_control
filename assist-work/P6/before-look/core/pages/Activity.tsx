import { IconAlertTriangle } from '@tabler/icons-react';
import { useCallback, useEffect, useState, type CSSProperties } from 'react';
import { useAct } from '../act/useAct.ts';
import { Button } from '../kit/Button.tsx';
import { Row, Section } from '../kit/Rows.tsx';
import { Screen } from '../kit/Screen.tsx';
import { Empty, ErrorState, Loading } from '../kit/States.tsx';
import { formatTime, formatWhen } from '../lib/format.ts';
import { asVpcError, type VpcError } from '../net/error.ts';
import { usePc, useSession, useTopicState } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import type { AuditRow } from '../types/devices.ts';
import type { Job } from '../types/wire.ts';
import { auditText } from './auditText.ts';
import css from './pages.module.css';

const PAGE = 100;
const FEW = 6;
const AGAIN_MS = 30_000;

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
  const { unlocked } = useSession();
  const { data } = useTopicState('jobs', {}, { pause: !unlocked });
  const act = useAct();
  const jobs = [...((data as { rows: Job[] } | null)?.rows ?? [])].sort((a, b) => b.started - a.started);
  if (!jobs.length) return null;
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

type Audit = { rows: AuditRow[] | null; more: boolean; error: VpcError | null; read: (before?: number) => Promise<void> };

/** The audit log of the PC, read once and on demand; it can be read without an unlock, except in a browser. */
function useAudit(limit: number): Audit {
  const act = useAct();
  const { state, unlocked } = useSession();
  const [rows, setRows] = useState<AuditRow[] | null>(null);
  const [more, setMore] = useState(false);
  const [error, setError] = useState<VpcError | null>(null);
  const read = useCallback(async (before?: number) => {
    try {
      const answer = await act('vpc.audit', { limit, ...(before === undefined ? {} : { before }) }, { quiet: true }) as { rows: AuditRow[]; more: boolean };
      setRows((old) => (before === undefined ? answer.rows : [...(old ?? []), ...answer.rows]));
      setMore(answer.more);
      setError(null);
    } catch (reason) {
      setError(asVpcError(reason));
    }
  }, [act, limit]);
  useEffect(() => { if (state === 'ready' || state === 'locked') void read(); }, [state, unlocked, read]);
  return { rows, more, error, read };
}

function Line({ row }: { row: AuditRow }) {
  const { actions } = useSession();
  const { title, what, failed } = auditText(row, actions);
  return (
    <Row title={title} note={[what, row.label].filter(Boolean).join(' · ') || undefined} danger={failed} icon={failed ? IconAlertTriangle : undefined}
      value={formatTime(row.ts)} />
  );
}

function Log() {
  const { rows, more, error, read } = useAudit(PAGE);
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
      {more && <div className={css.more}><Button onClick={() => read(rows.at(-1)!.seq)}>Show earlier</Button></div>}
    </>
  );
}

/** The last few lines under a card of a wide window, where there is room for them. */
export function Lately() {
  const pc = usePc();
  const { rows, read } = useAudit(FEW);
  useEffect(() => {
    const timer = window.setInterval(() => void read(), AGAIN_MS);
    return () => clearInterval(timer);
  }, [read]);
  if (!rows?.length) return null;
  return (
    <Section title={`Lately on ${pc.name}`} action={<Button kind="plain" onClick={() => go([pc.name, 'settings', 'activity'])}>All</Button>}>
      {rows.map((row) => <Line key={row.seq} row={row} />)}
    </Section>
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

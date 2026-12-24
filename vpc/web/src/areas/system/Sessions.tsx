import { ErrorState, formatDuration, Loading, Row, Section, usePc, type VpcError } from '../../core/index.ts';
import type { SessionRow } from './types.ts';

const RECENT = 600;          // seconds after which somebody at a shared PC is not "just now"

const idle = (seconds: number | null): string => {
  if (seconds === null) return '';
  return seconds < 60 ? 'in use now' : `idle ${formatDuration(seconds)}`;
};

/** Who is logged in, locked or not, and since when idle. */
export function Sessions({ rows, error }: { rows: SessionRow[] | undefined; error: VpcError | null }) {
  const pc = usePc();
  if (!rows) return error ? <ErrorState error={error} /> : <Loading />;
  const recent = rows.map((row) => row.idle_s).filter((value): value is number => value !== null && value < RECENT);
  return (
    <Section title="Logged in"
      note={pc.shared && recent.length ? `A colleague used the desk ${formatDuration(Math.max(60, Math.min(...recent)))} ago.` : undefined}>
      {rows.map((row) => (
        <Row key={row.id} title={row.user} note={[row.remote ? 'from afar' : 'at this PC', idle(row.idle_s)].filter(Boolean).join(', ')}
          value={row.locked ? 'locked' : 'unlocked'} />
      ))}
      {!rows.length && <Row title="Nobody is logged in." />}
    </Section>
  );
}

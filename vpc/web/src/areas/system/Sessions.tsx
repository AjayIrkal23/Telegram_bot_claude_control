import { formatDuration, Loading, Row, Section, useLinkState, usePc, type VpcError } from '../../core/index.ts';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { SessionRow } from './types.ts';

const RECENT = 600;          // seconds after which somebody at a shared PC is not "just now"
const NO_SCREEN = new Set(['tty', 'unspecified']);     // a login by SSH or at a console has no lock: logind says "no" for all of them

const idle = (seconds: number | null): string => {
  if (seconds === null) return '';
  return seconds < 60 ? 'in use now' : `idle ${formatDuration(seconds)}`;
};

/** Who is logged in, locked or not, and since when idle. Until the PC answered it waits with grey bars, as the settings above it do. */
export function Sessions({ rows, error, stale, again }: { rows: SessionRow[] | undefined; error: VpcError | null; stale: boolean; again: () => void }) {
  const pc = usePc();
  const gone = useLinkState().state === 'offline';          // the settings above say that the PC does not answer
  if (!rows && !error) return gone ? null : <Section title="Logged in"><Loading count={2} onRetry={again} /></Section>;
  const recent = (rows ?? []).map((row) => row.idle_s).filter((value): value is number => value !== null && value < RECENT);
  return (
    <Section title="Logged in"
      note={pc.shared && recent.length ? `A colleague used the desk ${formatDuration(Math.max(60, Math.min(...recent)))} ago.` : undefined}>
      <Trouble error={error} again={again} />
      <div className={css.stale} data-stale={(stale && rows !== undefined) || undefined}>
        {rows?.map((row) => (
          <Row key={row.id} title={row.user} note={[row.remote ? 'from afar' : 'at this PC', idle(row.idle_s)].filter(Boolean).join(', ')}
            value={NO_SCREEN.has(row.type) ? undefined : row.locked ? 'locked' : 'unlocked'} />
        ))}
        {rows?.length === 0 && <Row title="Nobody is logged in." />}
      </div>
    </Section>
  );
}

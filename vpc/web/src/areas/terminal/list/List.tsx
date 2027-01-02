import { Badge, Button, Empty, formatAgo, Row, Section, usePc, useSession, useSystem, type VpcError } from '../../../core/index.ts';
import { Silent } from '../../overview/Silent.tsx';
import { Unread } from '../../overview/Unread.tsx';
import { SHELLS } from '../history/search.ts';
import type { TermRow } from '../types/term.ts';
import { noun } from '../lib/words.ts';
import { shortened } from '../paths/paths.ts';
import { FoldersFailed, useFolders } from './folders.tsx';
import css from './list.module.css';
import { useNewTerminal } from './NewSheet.tsx';

const OFFERED = 4;

/** What runs in a terminal, in a few words. A line that is too long breaks before a dot, and never inside "12 min ago". */
export function saysOf(row: TermRow, home?: string): string {
  const does = row.dead ? (row.status === null ? 'ended' : `ended with ${row.status}`) : `opened ${formatAgo(row.created)}`;
  return [row.dead ? '' : row.command, shortened(row.folder, home), does.replaceAll(' ', '\u00a0')].filter(Boolean).join(' ·\u00a0');
}
export const isBusy = (row: TermRow): boolean => !row.dead && !SHELLS.has(row.command);

export type ListProps = {
  rows: TermRow[] | null; error: VpcError | null; /** Asks for the list once more. */ again: () => void; stale: boolean; chosen?: string; onOpen: (id: string) => void;
  /** Asks for folder and name of a new one. That sheet belongs to the page around it, so that it outlives the list when a tablet is turned. */
  onNew: (as: 'me' | 'root') => void;
  /** For the narrow column of a computer: no offers below. */
  slim?: boolean;
};

/** Every terminal of this PC, also those that another device opened. They go on when the app is closed. */
export function List({ rows, error, again, stale, chosen, onOpen, onNew, slim }: ListProps) {
  const pc = usePc();
  const words = useSystem();
  const { actions, unlocked, state } = useSession();
  const make = useNewTerminal();
  const { folders, error: unread, retry } = useFolders(unlocked, rows?.length ?? 0);

  // The core keeps the last list behind the lock; its names, programs and folders need the unlock (security.md 6).
  if (!rows || !unlocked) return <Unread error={error} again={again} />;
  const there = new Set(rows.map(({ folder }) => folder));
  const offers = (folders?.recent ?? []).filter((path) => !there.has(path)).slice(0, OFFERED);
  return (
    <div className={css.list} data-stale={stale || undefined}>
      {!slim && <Silent />}
      {rows.length > 0 ? (
        <Section>
          {rows.map((row) => (
            <Row key={row.id} selected={row.id === chosen} onClick={() => onOpen(row.id)}
              lead={<span className={css.dot} data-busy={isBusy(row) || undefined} data-dead={row.dead || undefined} role="img" aria-label={row.dead ? 'ended' : isBusy(row) ? 'running' : 'waiting'} />}
              title={<span className={css.title}><span className={css.name} data-cut title={row.title}>{row.title}</span>{row.root && <Badge tone="danger">{words.root}</Badge>}</span>}
              note={<span className={css.says} data-cut title={row.folder}>{saysOf(row, folders?.home)}</span>} />
          ))}
        </Section>
      ) : <Empty text={`No ${noun(words)} open on ${pc.name}.`} />}
      <div className={css.buttons}>
        <Button kind="primary" disabled={state !== 'ready'} onClick={() => onNew('me')}>New {noun(words)}</Button>
        {actions.has('term.root.new') && <Button disabled={state !== 'ready'} onClick={() => onNew('root')}>{words.asRoot}</Button>}
      </div>
      {!slim && unread && <FoldersFailed error={unread} onRetry={retry} />}
      {!slim && offers.length > 0 && (
        <Section title="Open again">
          {offers.map((path) => <Row key={path} title={words.path.name(path)} note={shortened(path, folders?.home)} onClick={async () => onOpen(await make(path))} />)}
        </Section>
      )}
    </div>
  );
}

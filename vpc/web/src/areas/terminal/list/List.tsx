import { IconFolder, IconPlus, IconShieldHalf, IconTerminal2 } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Badge, Button, Empty, ErrorState, formatAgo, Loading, Row, Section, useAct, usePc, useSession, useSystem, type VpcError } from '../../../core/index.ts';
import { SHELLS } from '../history/search.ts';
import type { Folders, TermRow } from '../types/term.ts';
import { noun } from '../lib/words.ts';
import css from './list.module.css';
import { useNewTerminal } from './NewSheet.tsx';

const OFFERED = 4;

/** What runs in a terminal, in a few words. */
export function saysOf(row: TermRow, home: string): string {
  const own = home && row.folder.startsWith(home) && /^$|^[\\/]/.test(row.folder.slice(home.length));
  const folder = own ? `~${row.folder.slice(home.length)}` : row.folder;
  const does = row.dead ? `ended with ${row.status ?? '?'}` : `opened ${formatAgo(row.created)}`;
  return [row.dead ? '' : row.command, folder, does].filter(Boolean).join(' · ');
}
export const isBusy = (row: TermRow): boolean => !row.dead && !SHELLS.has(row.command);

export type ListProps = {
  rows: TermRow[] | null; error: VpcError | null; stale: boolean; chosen?: string; onOpen: (id: string) => void;
  /** Asks for folder and name of a new one. That sheet belongs to the page around it, so that it outlives the list when a tablet is turned. */
  onNew: (as: 'me' | 'root') => void;
  /** For the narrow column of a computer: no offers below. */
  slim?: boolean;
};

/** Every terminal of this PC, also those that another device opened. They go on when the app is closed. */
export function List({ rows, error, stale, chosen, onOpen, onNew, slim }: ListProps) {
  const pc = usePc();
  const act = useAct();
  const words = useSystem();
  const { actions, unlocked } = useSession();
  const make = useNewTerminal();
  const [folders, setFolders] = useState<Folders | null>(null);
  const count = rows?.length ?? 0;
  useEffect(() => { if (unlocked) act('term.folders', {}, { quiet: true }).then(setFolders, () => {}); }, [act, unlocked, count]);

  if (!rows) return error ? <ErrorState error={error} /> : <Loading />;
  const there = new Set(rows.map(({ folder }) => folder));
  const offers = (folders?.recent ?? []).filter((path) => !there.has(path)).slice(0, OFFERED);
  return (
    <div className={css.list} data-stale={stale || undefined}>
      {rows.length > 0 ? (
        <Section>
          {rows.map((row) => (
            <Row key={row.id} selected={row.id === chosen} onClick={() => onOpen(row.id)}
              lead={<span className={css.dot} data-busy={isBusy(row) || undefined} data-dead={row.dead || undefined} role="img" aria-label={row.dead ? 'ended' : isBusy(row) ? 'running' : 'waiting'} />}
              title={<span className={css.title}><span className={css.name} data-cut title={row.title}>{row.title}</span>{row.root && <Badge tone="danger">{words.root}</Badge>}</span>}
              note={<span className={css.says} data-cut title={row.folder}>{saysOf(row, folders?.home ?? '')}</span>} />
          ))}
        </Section>
      ) : <Empty icon={IconTerminal2} text={`No ${noun(words)} open on ${pc.name}.`} />}
      <div className={css.buttons}>
        <Button kind="primary" icon={IconPlus} onClick={() => onNew('me')}>New {noun(words)}</Button>
        {actions.has('term.root.new') && <Button icon={IconShieldHalf} onClick={() => onNew('root')}>{words.asRoot}</Button>}
      </div>
      {!slim && offers.length > 0 && (
        <Section title="Open again">
          {offers.map((path) => <Row key={path} icon={IconFolder} title={words.path.name(path)} note={path} onClick={async () => onOpen(await make(path))} />)}
        </Section>
      )}
    </div>
  );
}

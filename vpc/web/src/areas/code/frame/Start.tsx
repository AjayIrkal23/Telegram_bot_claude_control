import { IconFolderCode } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { ErrorState, Loading, Row, Section, useAct, type VpcError } from '../../../core/index.ts';
import type { Desk } from '../work/desk.ts';
import { asError } from '../work/error.ts';
import css from './frame.module.css';

type Folders = { home: string; recent: string[]; projects: { name: string; path: string }[] };

/** Before a project is chosen: those of last time, and all that this PC has. */
export function Start({ desk, onOpen }: { desk: Desk; onOpen: (folder: string) => unknown }) {
  const act = useAct();
  const [folders, setFolders] = useState<Folders | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [round, setRound] = useState(0);
  useEffect(() => { act('term.folders', {}, { quiet: true }).then(setFolders, (failed) => setError(asError(failed))); }, [act, round]);
  const { recent } = desk.kept;
  const others = folders?.projects.filter(({ path }) => !recent.some(({ root }) => root === path)) ?? [];
  return (
    <div className={css.start}>
      {recent.length > 0 && <Section title="Open last">{recent.map(({ root, name }) => <Row key={root} icon={IconFolderCode} title={name} note={root} onClick={() => onOpen(root)} />)}</Section>}
      {folders ? others.length > 0 && <Section title={`Projects on ${desk.pc}`}>{others.map(({ name, path }) => <Row key={path} icon={IconFolderCode} title={name} onClick={() => onOpen(path)} />)}</Section>
        : error ? <ErrorState error={error} onRetry={() => { setError(null); setRound(round + 1); }} /> : <Loading count={6} />}
    </div>
  );
}

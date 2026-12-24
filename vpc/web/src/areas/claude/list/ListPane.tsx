import { useState } from 'react';
import { ErrorState, Loading, Row, SearchField, Section, usePc, useSession } from '../../../core/index.ts';
import css from '../claude.module.css';
import { useSessions, type useQuery } from '../hooks/useClaude.ts';
import { show } from '../lib/reach.ts';
import { claudeText, forEverybody, githubText } from '../lib/words.ts';
import type { Account } from '../types/claude.ts';
import { None } from './None.tsx';
import { ProjectList } from './ProjectList.tsx';
import { RunningRow } from './RunningRow.tsx';

type Props = { place: string; account: ReturnType<typeof useQuery<Account>> };

/** What runs, the projects, the logins. While he searches, only the projects. */
export function ListPane({ place, account }: Props) {
  const [text, setText] = useState('');
  const { state } = useSession();
  const query = text.trim();
  return (
    <>
      <div className={css.search}><SearchField value={text} onChange={setText} placeholder="Search a project" /></div>
      <div className={css.scroll} data-old={state !== 'ready' || undefined}>
        {!query && <Running place={place} />}
        <ProjectList query={query} place={place} onAll={() => setText('')} />
        {!query && <Logins place={place} account={account} />}
      </div>
    </>
  );
}

function Running({ place }: { place: string }) {
  const { rows, error } = useSessions();
  const twice = (label: string) => rows!.filter((row) => row.label === label).length > 1;
  return (
    <Section title="Running">
      {!rows && (error ? <ErrorState error={error} /> : <Loading count={2} />)}
      {rows?.length === 0 && <None text="No session is running." />}
      {rows?.map((row) => <RunningRow key={row.key} row={row} folder={twice(row.label)} selected={place === `session:${row.key}`} />)}
    </Section>
  );
}

function Logins({ place, account: { data, error, reload } }: Props) {
  const pc = usePc();
  return (
    <Section title="Logins" note={pc.shared ? forEverybody(pc.name) : undefined}>
      {!data && error ? <ErrorState error={error} onRetry={reload} /> : (
        <>
          <Row title="Claude" value={data ? claudeText(data.claude) : '…'} selected={place === 'claude'} onClick={() => show(pc.name, 'claude')} />
          <Row title="GitHub" value={data ? githubText(data.github) : '…'} selected={place === 'github'} onClick={() => show(pc.name, 'github')} />
        </>
      )}
    </Section>
  );
}

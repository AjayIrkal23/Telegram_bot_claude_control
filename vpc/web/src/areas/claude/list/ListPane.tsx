import { useState } from 'react';
import { ErrorState, Row, SearchField, Section, usePc, useSession } from '../../../core/index.ts';
import { Silent } from '../../overview/Silent.tsx';
import { Unread } from '../../overview/Unread.tsx';
import css from '../claude.module.css';
import { useSessions, type Query } from '../hooks/useClaude.ts';
import { show } from '../lib/reach.ts';
import { claudeText, forEverybody, githubText } from '../lib/words.ts';
import type { Account, Projects } from '../types/claude.ts';
import { None } from './None.tsx';
import { ProjectList } from './ProjectList.tsx';
import { RunningRow } from './RunningRow.tsx';

type Props = { place: string; account: Query<Account> };

/** What runs, the projects, the logins. While he searches, only the projects. */
export function ListPane({ place, account, projects }: Props & { projects: Query<Projects> }) {
  const [text, setText] = useState('');
  const { state } = useSession();
  const query = text.trim();
  return (
    <>
      <div className={css.search}><SearchField value={text} onChange={setText} placeholder="Search a project" /></div>
      <div className={css.scroll} data-old={state !== 'ready' || undefined}>
        <Silent />
        {!query && <Running place={place} />}
        <ProjectList projects={projects} query={query} place={place} onAll={() => setText('')} />
        {!query && <Logins place={place} account={account} />}
      </div>
    </>
  );
}

function Running({ place }: { place: string }) {
  const { rows, error, again } = useSessions();
  const twice = (label: string) => rows!.filter((row) => row.label === label).length > 1;
  return (
    <Section title="Running">
      {!rows && <Unread error={error} again={again} count={2} part />}
      {rows?.length === 0 && <None text="No session is running." />}
      {rows?.map((row) => <RunningRow key={row.key} row={row} folder={twice(row.label)} selected={place === `session:${row.key}`} />)}
    </Section>
  );
}

function Logins({ place, account: { data, error, reload } }: Props) {
  const pc = usePc();
  return (
    <Section title="Logins">
      {pc.shared && <p className={css.quiet}>{forEverybody(pc.name)}</p>}
      {!data && error ? <ErrorState error={error} onRetry={reload} /> : (
        <div className={css.logins}>
          <Row title="Claude" value={data ? claudeText(data.claude) : '…'} selected={place === 'claude'} onClick={() => show(pc.name, 'claude')} />
          <Row title="GitHub" value={data ? githubText(data.github) : '…'} selected={place === 'github'} onClick={() => show(pc.name, 'github')} />
        </div>
      )}
    </Section>
  );
}

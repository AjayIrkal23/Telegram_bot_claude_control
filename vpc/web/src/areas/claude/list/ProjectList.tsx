import { Button, Empty, ErrorState, Loading, Row, Section, usePc } from '../../../core/index.ts';
import css from '../claude.module.css';
import { useQuery } from '../hooks/useClaude.ts';
import { show } from '../lib/reach.ts';
import { HOME } from '../lib/words.ts';
import type { Projects } from '../types/claude.ts';
import { None } from './None.tsx';

export function ProjectList({ query, place, onAll }: { query: string; place: string; onAll: () => void }) {
  const pc = usePc();
  const { data, error, reload } = useQuery<Projects>('claude.projects');
  if (!data) return <Section title="Projects">{error ? <ErrorState error={error} onRetry={reload} /> : <Loading count={6} onRetry={reload} />}</Section>;
  const { names, root } = data;
  const found = names.filter((name) => name.toLowerCase().includes(query.toLowerCase()));
  return (
    <Section title="Projects" action={names.length > 0 && <span className={css.count}>{query ? `${found.length} of ${names.length}` : `${names.length} folders`}</span>}>
      {!query && <Row title={HOME} selected={place === 'project:'} onClick={() => show(pc.name, 'project:')} />}
      {!query && !names.length && <None text={`No folders yet in ${root}`} />}
      {query && !found.length && <Empty text="No folder matches. Try another name." action={<Button onClick={onAll}>All projects</Button>} />}
      {found.length > 0 && (
        <div className={css.folders}>
          {found.map((name) => <Row key={name} title={name} selected={place === `project:${name}`} onClick={() => show(pc.name, `project:${name}`)} />)}
        </div>
      )}
    </Section>
  );
}

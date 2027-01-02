import { Button, Empty, ErrorState, Loading, Row, Section, usePc, useSession } from '../../../core/index.ts';
import css from '../claude.module.css';
import type { Query } from '../hooks/useClaude.ts';
import { show } from '../lib/reach.ts';
import { folders, HOME } from '../lib/words.ts';
import type { Projects } from '../types/claude.ts';
import { None } from './None.tsx';

type Props = { projects: Query<Projects>; query: string; place: string; onAll: () => void };

export function ProjectList({ projects: { data, error, reload }, query, place, onAll }: Props) {
  const pc = usePc();
  const { state } = useSession();
  if (!data) {
    // A folder that cannot be read is named under the sentence; what the system said stays in the log of the PC.
    const wrong = error?.extra.folder ? <Empty text={error.msg} note={error.extra.folder} action={<Button onClick={reload}>Try again</Button>} />
      : error && <ErrorState error={error} onRetry={reload} />;
    return <Section title="Projects">{wrong || state !== 'offline' && <Loading count={6} onRetry={reload} />}</Section>;
  }
  const { names, root } = data;
  const found = names.filter((name) => name.toLowerCase().includes(query.toLowerCase()));
  return (
    <Section title="Projects" action={names.length > 0 && <span className={css.count}>{query ? `${found.length} of ${names.length}` : folders(names.length)}</span>}>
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

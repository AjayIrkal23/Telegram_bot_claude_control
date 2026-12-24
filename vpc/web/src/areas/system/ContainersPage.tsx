import { useState } from 'react';
import { Empty, ErrorState, formatBytes, Loading, Row, Screen, Section, usePc, useTopic } from '../../core/index.ts';
import { ContainerLogs } from './ContainerLogs.tsx';
import { ContainerSheet } from './ContainerSheet.tsx';
import type { ContainerRow } from './types.ts';

/** Containers by compose project; a tap opens its buttons, `rest` the output of one. */
export function ContainersPage({ rest }: { rest: string[] }) {
  if (rest[0]) return <ContainerLogs id={rest[0]} />;
  return <Containers />;
}

function figures(row: ContainerRow): string | undefined {
  if (row.state !== 'running') return row.state;
  const cpu = row.cpu === null ? '—' : `${Math.round(row.cpu)} %`;
  return row.mem === null ? cpu : `${cpu}, ${formatBytes(row.mem)}`;
}

function Containers() {
  const pc = usePc();
  const [picked, setPicked] = useState<string | null>(null);
  const { data, error, stale } = useTopic<{ rows: ContainerRow[] }>('containers');
  const projects = [...new Set(data?.rows.map((row) => row.project))];
  const found = data?.rows.find((row) => row.id === picked);
  return (
    <Screen title="Containers">
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && !data.rows.length && <Empty text={`${pc.name} has no container.`} />}
      <div data-stale={(stale && data !== null) || undefined}>
        {projects.map((project) => (
          <Section key={project} title={project || 'On their own'}>
            {data!.rows.filter((row) => row.project === project).map((row) => (
              <Row key={row.id} title={row.name} note={[row.image, ...row.ports].join(', ')} value={figures(row)} onClick={() => setPicked(row.id)} />
            ))}
          </Section>
        ))}
      </div>
      {found && <ContainerSheet row={found} onClose={() => setPicked(null)} />}
    </Screen>
  );
}

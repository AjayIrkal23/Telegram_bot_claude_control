import { useState } from 'react';
import { Empty, formatBytes, Row, Screen, Section, usePc } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Silent } from '../overview/Silent.tsx';
import { ContainerLogs } from './ContainerLogs.tsx';
import { ContainerSheet, portsOf } from './ContainerSheet.tsx';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { ContainerRow } from './types.ts';

/** Containers by compose project; a tap opens its buttons, `rest` the output of one. */
export function ContainersPage({ rest }: { rest: string[] }) {
  if (rest[0]) return <ContainerLogs key={rest[0]} id={rest[0]} />;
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
  const { data, error, stale, again } = useAsked<{ rows: ContainerRow[] }>('containers');
  const projects = [...new Set(data?.rows.map((row) => row.project))];
  const found = data?.rows.find((row) => row.id === picked);
  return (
    <Screen title="Containers">
      {data && <Silent />}
      {!data && <Unread error={error} again={again} />}
      {data && <Trouble error={error} again={again} />}
      {data && !data.rows.length && <Empty text={`${pc.name} has no container.`} />}
      <div className={css.stale} data-stale={(stale && data !== null) || undefined}>
        {projects.map((project) => (
          <Section key={project} title={project || 'On their own'}>
            {data!.rows.filter((row) => row.project === project).map((row) => (
              <Row key={row.id} title={row.name} note={<>{row.image}{row.ports.length > 0 && ', '}{portsOf(row)}</>} value={figures(row)} onClick={() => setPicked(row.id)} />
            ))}
          </Section>
        ))}
      </div>
      {found && <ContainerSheet row={found} onClose={() => setPicked(null)} />}
    </Screen>
  );
}

import { useState } from 'react';
import { Button, ErrorState, formatBytes, Loading, Row, Section, Sheet, useAct, usePc, useTopic } from '../../core/index.ts';
import css from './system.module.css';
import type { Pm2Row } from './types.ts';

const figures = (row: Pm2Row) => `${Math.round(row.cpu ?? 0)} %, ${formatBytes(row.mem ?? 0)}`;

/** The programs of pm2: state, restarts and figures; a tap for Start, Stop, Restart (on a PC others use: held and with the PIN). */
export function Pm2Tab() {
  const [picked, setPicked] = useState<number | null>(null);
  const { data, error, stale } = useTopic<{ rows: Pm2Row[] }>('pm2');
  const found = data?.rows.find((row) => row.id === picked);
  return (
    <div className={css.scroll} data-stale={(stale && data !== null) || undefined}>
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && (
        <Section note="After a restart of the PC pm2 starts what it had saved.">
          {data.rows.map((row) => (
            <Row key={row.id} title={row.name} note={`${row.status}, ${row.restarts} restarts`} value={figures(row)} onClick={() => setPicked(row.id)} />
          ))}
          {!data.rows.length && <Row title="pm2 runs no program." />}
        </Section>
      )}
      {found && <Pm2Sheet row={found} onClose={() => setPicked(null)} />}
    </div>
  );
}

function Pm2Sheet({ row, onClose }: { row: Pm2Row; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const run = (op: string) => () => act('pm2.op', { id: row.id, name: row.name, op });
  return (
    <Sheet open onClose={onClose} title={row.name} pc={pc.name}>
      <Row title="State" value={row.status} />
      <Row title="Restarts" value={row.restarts} />
      <Row title="Processor and memory" value={figures(row)} />
      <div className={css.buttons}>
        {row.status !== 'online' && <Button onClick={run('start')}>Start</Button>}
        {row.status === 'online' && <Button onClick={run('stop')}>Stop</Button>}
        <Button onClick={run('restart')}>Restart</Button>
      </div>
    </Sheet>
  );
}

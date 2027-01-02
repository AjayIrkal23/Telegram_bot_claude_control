import { useState } from 'react';
import { Button, formatBytes, Row, Section, Sheet, useAct, usePc } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Silent } from '../overview/Silent.tsx';
import { Keys } from './Keys.tsx';
import { useHas } from './protection.ts';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { Pm2Row } from './types.ts';
import { RUNS_AGAIN } from './words.ts';

const figures = ({ cpu, mem }: Pm2Row) => `${cpu === null ? '—' : `${Math.round(cpu)} %`}, ${mem === null ? '—' : formatBytes(mem)}`;
/** Nothing of it runs: Start. Everything else (online, launching, waiting to restart) can be stopped. */
const DOWN = ['stopped', 'errored'];

/** The programs of pm2: state, restarts and figures; a tap for Start, Stop, Restart (on a PC others use: held and with the PIN). */
export function Pm2Tab() {
  const [picked, setPicked] = useState<number | null>(null);
  const { data, error, stale, again } = useAsked<{ rows: Pm2Row[] }>('pm2');
  const found = data?.rows.find((row) => row.id === picked);
  return (
    <div className={css.scroll} data-stale={(stale && data !== null) || undefined}>
      {data && <Silent />}
      {!data && <Unread error={error} again={again} />}
      {data && <Trouble error={error} again={again} />}
      {data && (
        <Section note="After a restart of the PC pm2 starts what it had saved.">
          {data.rows.map((row) => (
            <Row key={row.id} title={row.name} note={`${row.status}, ${row.restarts} ${row.restarts === 1 ? 'restart' : 'restarts'}`} value={figures(row)} onClick={() => setPicked(row.id)} />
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
  const has = useHas();
  const down = DOWN.includes(row.status);
  const does: Record<string, string> = {
    start: '', restart: down ? '' : ` ${RUNS_AGAIN}`, stop: pc.shared ? ' Colleagues may use it: it stands still until somebody starts it again.' : '',
  };
  const run = (op: string) => () => act('pm2.op', { id: row.id, name: row.name, op }, { vars: { note: does[op] } });
  return (
    <Sheet open onClose={onClose} title={row.name} pc={pc.name}>
      <Row title="State" value={row.status} />
      <Row title="Restarts" value={row.restarts} />
      <Row title="Processor and memory" value={figures(row)} />
      {has('pm2.op') && (
        <Keys>
          {down && <Button onClick={run('start')}>Start</Button>}
          {!down && <Button onClick={run('stop')}>Stop</Button>}
          <Button onClick={run('restart')}>Restart</Button>
        </Keys>
      )}
    </Sheet>
  );
}

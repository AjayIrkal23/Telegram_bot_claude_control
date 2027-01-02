import { IconFileText } from '@tabler/icons-react';
import { Fragment } from 'react';
import { Button, go, Row, Sheet, useAct, usePc } from '../../core/index.ts';
import { Keys } from './Keys.tsx';
import { useHas } from './protection.ts';
import css from './system.module.css';
import type { ContainerRow } from './types.ts';
import { RUNS_AGAIN } from './words.ts';

/** What Docker counts as up: Stop ends it, also a paused one or one that restarts over and over; Start would do nothing. */
const UP = ['running', 'restarting', 'paused'];

/** Each in one piece, with its comma: a line may end after the hyphen of "8080->80/tcp", and would cut the arrow in two. */
export const portsOf = ({ ports }: ContainerRow) => ports.map((one, i) => <Fragment key={one}><span className={css.whole}>{one}{i < ports.length - 1 && ','}</span>{' '}</Fragment>);

/** A protected container needs the held button, whose question says what stops (CVAT: its containers are removed); the sheet says nothing of it before. */
export function ContainerSheet({ row, onClose }: { row: ContainerRow; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const has = useHas();
  const [level, why] = row.protect ?? [];
  const up = UP.includes(row.state);
  const able = level !== 'refuse' && has('container.op');
  const kind = level === 'danger' ? 'danger' : 'soft';
  // The protection is against its end (contracts 10.2): a start needs no PIN, and its question must not say that something stops.
  const run = (op: string) => () => (level === 'danger' && op !== 'start'
    ? act('container.protected', { id: row.id, op }, { vars: { name: row.name, why: op === 'stop' ? why! : up ? RUNS_AGAIN : '' } })
    : act('container.op', { id: row.id, op }, { vars: { name: row.name } }));
  return (
    <Sheet open onClose={onClose} title={row.name} pc={pc.name}>
      {level === 'refuse' && <p className={css.why}>{why}</p>}
      <Row title="State" note={row.status} />
      <Row title="Image" note={row.image} />
      {row.ports.length > 0 && <Row title="Ports" note={portsOf(row)} />}
      <Keys>
        {able && !up && <Button onClick={run('start')}>Start</Button>}
        {able && up && <Button kind={kind} onClick={run('stop')}>Stop</Button>}
        {able && <Button kind={kind} onClick={run('restart')}>Restart</Button>}
        <Button icon={IconFileText} onClick={() => go([pc.name, 'settings', 'containers', row.id])}>Logs</Button>
      </Keys>
    </Sheet>
  );
}

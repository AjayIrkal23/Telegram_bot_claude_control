import { IconFileText } from '@tabler/icons-react';
import { Button, go, Row, Sheet, useAct, usePc } from '../../core/index.ts';
import css from './system.module.css';
import type { ContainerRow } from './types.ts';

/** A protected container says why before anything (CVAT: its containers are removed on stop) and needs the held button. */
export function ContainerSheet({ row, onClose }: { row: ContainerRow; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const [level, why] = row.protect ?? [];
  const running = row.state === 'running';
  const run = (op: string) => () => (level === 'danger'
    ? act('container.protected', { id: row.id, op }, { vars: { name: row.name, why: why! } })
    : act('container.op', { id: row.id, op }, { vars: { name: row.name } }));
  return (
    <Sheet open onClose={onClose} title={row.name} pc={pc.name} danger={level === 'danger'}>
      {why && <p className={css.why}>{why}</p>}
      <Row title="State" value={row.status} />
      <Row title="Image" note={row.image} />
      {row.ports.length > 0 && <Row title="Ports" note={row.ports.join(', ')} />}
      <div className={css.buttons}>
        {level !== 'refuse' && !running && <Button onClick={run('start')}>Start</Button>}
        {level !== 'refuse' && running && <Button kind={level === 'danger' ? 'danger' : 'soft'} onClick={run('stop')}>Stop</Button>}
        {level !== 'refuse' && <Button kind={level === 'danger' ? 'danger' : 'soft'} onClick={run('restart')}>Restart</Button>}
        <Button icon={IconFileText} onClick={() => go([pc.name, 'settings', 'containers', row.id])}>Logs</Button>
      </div>
    </Sheet>
  );
}

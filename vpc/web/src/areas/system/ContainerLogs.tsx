import { useState } from 'react';
import { Button, Empty, ErrorState, Loading, Screen, useTopic } from '../../core/index.ts';
import { LogList, type Shown } from './LogList.tsx';
import css from './system.module.css';
import type { Batch, ContainerRow, LogRow } from './types.ts';
import { useLines } from './useLines.ts';

/** The output of one container, followed while the page is open. */
export function ContainerLogs({ id }: { id: string }) {
  const [follow, setFollow] = useState(true);
  const boxes = useTopic<{ rows: ContainerRow[] }>('containers');
  const { data, error, stale } = useTopic<Batch<LogRow>>('container_logs', { id, follow });
  const { lines } = useLines(data, stale, `${id} ${follow}`);
  const name = boxes.data?.rows.find((row) => row.id === id)?.name ?? 'Container';
  const shown: Shown[] = lines.map((line) => ('skipped' in line ? line : { time: line.t, text: line.line, bad: line.stream === 'err' }));

  return (
    <Screen title={name} fill top={(
      <div className={css.line}>
        <p className={css.grow}>Output, newest at the end</p>
        <Button pressed={follow} kind={follow ? 'primary' : 'soft'} onClick={() => setFollow(!follow)}>Follow</Button>
      </div>
    )}>
      <div className={css.listBox}>
        {!shown.length && (error ? <ErrorState error={error} /> : data && !stale ? <Empty text="It has written nothing." /> : <Loading />)}
        {shown.length > 0 && <LogList label={`Output of ${name}`} lines={shown} follow={follow} />}
      </div>
    </Screen>
  );
}

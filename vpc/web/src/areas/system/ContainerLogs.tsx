import { IconPlayerPauseFilled, IconPlayerPlayFilled } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Empty, Screen, useTopic } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { LogList, type Shown } from './LogList.tsx';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { Batch, ContainerRow, LogRow } from './types.ts';
import { useLines } from './useLines.ts';
import { useStarts } from './useStarts.ts';

/** The output of one container, followed while the page is open. Follow off holds it still and ends the reading on the PC. */
export function ContainerLogs({ id }: { id: string }) {
  const [paused, setPaused] = useState(false);
  const [turn, setTurn] = useState(0);                       // after an error he asks once more
  const boxes = useTopic<{ rows: ContainerRow[] }>('containers');
  const box = boxes.data?.rows.find((row) => row.id === id);
  const name = box?.name ?? 'Container';
  // The PC reads `id` and `follow` only; `start` and `turn` make it another question, so that it is asked again. The lines stay until the answer.
  const start = useStarts(box?.status);
  const { data, error, stale } = useTopic<Batch<LogRow>>('container_logs', { id, follow: true, ...(start ? { start } : {}), ...(turn ? { turn } : {}) }, { pause: paused });
  const { lines, first, round } = useLines(data, stale, id);
  const shown: Shown[] = lines.map((line) => ('skipped' in line ? line : { time: line.t, text: line.line, bad: line.stream === 'err' }));

  const again = () => setTurn(turn + 1);
  return (
    <Screen title={name} fill top={(
      <div className={css.line}>
        <p className={css.grow}>{box?.status ?? 'Output'}</p>
        <Button icon={paused ? IconPlayerPlayFilled : IconPlayerPauseFilled} label="Follow" pressed={!paused} disabled={!paused && !shown.length}
          onClick={() => setPaused(!paused)} />
      </div>
    )}>
      <div className={css.listBox} data-stale={(error && shown.length > 0) || undefined}>
        {shown.length > 0 && <Silent />}
        {shown.length > 0 && <Trouble error={error} again={again} />}
        {!shown.length && (!error && data && !stale ? <Empty text="It has written nothing." /> : <Unread error={error} again={again} />)}
        {shown.length > 0 && <LogList label={`Output of ${name}`} lines={shown} follow={!paused} first={first} round={round} />}
      </div>
    </Screen>
  );
}

import { useState } from 'react';
import { Button, ErrorState, formatWhen, Loading, Row, Section, Sheet, useAct, usePc, useTopic } from '../../core/index.ts';
import css from './system.module.css';
import type { TimerRow } from './types.ts';

const when = (seconds: number | null, never: string) => (seconds === null ? never : formatWhen(seconds));

/** When each timer runs next and ran last; Start, Stop, Enable, Disable on the timer, and Run now, which starts its service. */
export function TimersTab() {
  const [turn, setTurn] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const { data, error } = useTopic<{ rows: TimerRow[] }>('timers', { turn });
  const found = data?.rows.find((row) => row.timer === picked);
  return (
    <div className={css.scroll}>
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && (
        <Section>
          {data.rows.map((row) => (
            <Row key={row.timer} title={row.timer.replace(/\.timer$/, '')} note={`next ${when(row.next, 'not planned')}, last ${when(row.last, 'never')}`}
              value={row.active === 'active' ? 'on' : 'off'} onClick={() => setPicked(row.timer)} />
          ))}
          {!data.rows.length && <Row title="There are no timers." />}
        </Section>
      )}
      {found && <TimerSheet row={found} onClose={() => setPicked(null)} onDone={() => setTurn((n) => n + 1)} />}
    </div>
  );
}

function TimerSheet({ row, onClose, onDone }: { row: TimerRow; onClose: () => void; onDone: () => void }) {
  const pc = usePc();
  const act = useAct();
  const run = async (unit: string, op: string) => { await act('svc.system', { unit, op }); onDone(); };
  return (
    <Sheet open onClose={onClose} title={row.timer} pc={pc.name}>
      <Row title="Next run" value={when(row.next, 'not planned')} />
      <Row title="Last run" value={when(row.last, 'never')} />
      <Row title="Starts" note={row.unit} />
      <div className={css.buttons}>
        <Button onClick={() => run(row.timer, row.active === 'active' ? 'stop' : 'start')}>{row.active === 'active' ? 'Stop' : 'Start'}</Button>
        <Button onClick={() => run(row.timer, row.enabled === 'enabled' ? 'disable' : 'enable')}>{row.enabled === 'enabled' ? 'Disable' : 'Enable'}</Button>
        <Button kind="primary" onClick={() => run(row.unit, 'start')}>Run now</Button>
      </div>
    </Sheet>
  );
}

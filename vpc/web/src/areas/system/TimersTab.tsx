import { useEffect, useState } from 'react';
import { Button, formatWhen, Row, Section, Sheet, useAct, usePc } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { Silent } from '../overview/Silent.tsx';
import { Keys } from './Keys.tsx';
import { useHas } from './protection.ts';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { TimerRow } from './types.ts';
import { useReread } from './useReread.ts';

const when = (seconds: number | null, never: string) => (seconds === null ? never : formatWhen(seconds));

/** systemd may run a timer some seconds after its time, and then plans the next one. */
const AFTER_MS = 5000;
const DAY_MS = 86_400_000;

/** The PC reads the timers once. Its next run is over at some point while they are on view, so they are read again then. */
function useDue(rows: TimerRow[] | undefined, reload: () => void): void {
  const due = Math.min(...(rows ?? []).flatMap(({ next }) => (next === null ? [] : [next * 1000 + AFTER_MS])).filter((at) => at > Date.now()));
  useEffect(() => {
    const wait = due - Date.now();
    if (wait > DAY_MS) return undefined;
    const timer = window.setTimeout(reload, wait);
    return () => clearTimeout(timer);
  }, [due, reload]);
}

/** When each timer runs next and ran last; Start, Stop, Enable, Disable on the timer, and Run now, which starts its service. */
export function TimersTab() {
  const [picked, setPicked] = useState<string | null>(null);
  const { data: timers, error, stale, reload } = useReread<{ rows: TimerRow[] }>('timers');
  useDue(timers?.rows, reload);
  const found = timers?.rows.find((row) => row.timer === picked);
  return (
    <div className={css.scroll} data-stale={(stale && timers !== null) || undefined}>
      {timers && <Silent />}
      {!timers && <Unread error={error} again={reload} />}
      {timers && <Trouble error={error} again={reload} />}
      {timers && (
        <Section>
          {timers.rows.map((row) => (
            <Row key={row.timer} title={row.timer.replace(/\.timer$/, '')} note={`next ${when(row.next, 'not planned')}, last ${when(row.last, 'never')}`}
              value={row.active === 'active' ? 'on' : 'off'} onClick={() => setPicked(row.timer)} />
          ))}
          {!timers.rows.length && <Row title="There are no timers." />}
        </Section>
      )}
      {found && <TimerSheet row={found} onClose={() => setPicked(null)} onDone={reload} />}
    </div>
  );
}

function TimerSheet({ row, onClose, onDone }: { row: TimerRow; onClose: () => void; onDone: () => void }) {
  const pc = usePc();
  const act = useAct();
  const has = useHas();
  const run = async (unit: string, op: string) => { await act('svc.system', { unit, op }); onDone(); };
  const on = row.active === 'active';
  // A `static` timer and one without a unit file cannot be enabled.
  const autostart = row.enabled.startsWith('enabled') ? 'disable' : row.enabled === 'disabled' ? 'enable' : null;
  return (
    <Sheet open onClose={onClose} title={row.timer} pc={pc.name}>
      <Row title="Next run" value={when(row.next, 'not planned')} />
      <Row title="Last run" value={when(row.last, 'never')} />
      {row.unit && <Row title="Starts" note={row.unit} />}
      {has('svc.system') && (
        <Keys>
          <Button onClick={() => run(row.timer, on ? 'stop' : 'start')}>{on ? 'Stop' : 'Start'}</Button>
          {autostart && <Button onClick={() => run(row.timer, autostart)}>{autostart === 'enable' ? 'Enable' : 'Disable'}</Button>}
          {row.unit && <Button kind="primary" onClick={() => run(row.unit, 'start')}>Run now</Button>}
        </Keys>
      )}
    </Sheet>
  );
}

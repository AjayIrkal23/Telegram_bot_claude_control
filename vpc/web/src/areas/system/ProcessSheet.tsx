import { Fragment, useState } from 'react';
import { Button, formatBytes, formatWhen, Row, Sheet, toast, useAct, useNow, usePc, useSession, useTopic } from '../../core/index.ts';
import { Keys } from './Keys.tsx';
import { useHas } from './protection.ts';
import css from './system.module.css';
import type { Identity, ProcRow, Procs } from './types.ts';

const FORCE_AFTER_MS = 5000;
const TICKS_A_SECOND = 100;          // how Linux counts the start of a program
const SEARCH_CAP = 500;              // the PC cuts a search off here (agent/system/procs.py): then a missing row says nothing

/** What a program is and what can be done with it. A protected one needs the held button, a refused one has no End. */
export function ProcessSheet({ first, others, onClose }: { first: ProcRow; others: ProcRow[]; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const has = useHas();
  const { unlocked } = useSession();
  const { data } = useTopic<Procs>('procs', { sort: 'cpu', q: String(first.pid), tree: false });
  const identity = useTopic<Identity>('identity');
  const found = data?.rows.find((row) => row.pid === first.pid && row.start === first.start);
  const row = found ?? first;
  const gone = data !== null && !found && data.rows.length < SEARCH_CAP;
  const [endedAt, setEndedAt] = useState<number | null>(null);
  const now = useNow(endedAt !== null && !gone);
  const [level, why] = row.protect ?? [];
  const base = { pid: row.pid, start: row.start };
  const vars = { name: row.name };
  const signal = level === 'danger' ? 'proc.protected' : row.own ? 'proc.signal' : 'proc.signal_any';
  const nice = row.own ? 'proc.nice' : 'proc.nice_any';
  const service = row.service?.user ? 'svc.user' : 'svc.system';
  const parent = [...(data?.rows ?? []), ...others].find((other) => other.pid === row.ppid)?.name;
  // Said only of what was read: a program of the kernel has none.
  const noCommand = row.cmd ? null : !unlocked ? 'The command line shows once the PC is unlocked.' : found ? 'It has no command line.' : null;
  const priority = row.nice > 0 ? `priority lowered by ${row.nice}` : row.nice < 0 ? `priority raised by ${-row.nice}` : undefined;

  const reason = level === 'danger' ? { ...vars, why: why! } : vars;
  const end = async () => {
    await act(signal, { ...base, sig: 'term' }, { vars: reason });
    setEndedAt(Date.now());
  };
  // The words of the registry are those of the gentle end, which lets a program save its work.
  const force = async () => {
    await act(signal, { ...base, sig: 'kill' }, { vars: reason, ownEnd: true, before: 'Force end {name} (pid {pid}) on {pc}? {why} Work that it has not saved is lost.' });
    toast(`Forced ${row.name} to end. Work that it had not saved is lost.`, 'info', pc.name);
  };
  const canEnd = level !== 'refuse' && has(signal);

  return (
    <Sheet open onClose={onClose} title={row.name} pc={pc.name}>
      {/* Why there is no End. What an End would do is said by its question, not before he has chosen it. */}
      {level === 'refuse' && <p className={css.why}>{why}</p>}
      {gone && <p className={css.why}>It has ended.</p>}
      {/* Word by word: a line may end after a hyphen, and would leave the "--" of an option alone at its end. */}
      {row.cmd && <p className={css.command}>{row.cmd.split(' ').map((word, i) => <Fragment key={i}>{i > 0 && ' '}<span className={css.whole}>{word}</span></Fragment>)}</p>}
      {noCommand && <p className={css.why}>{noCommand}</p>}
      <Row title="User" value={row.user} />
      <Row title="Processor" note={priority} value={`${Math.round(row.cpu)} %`} />
      <Row title="Memory" value={formatBytes(row.rss)} />
      <Row title="Number" value={row.pid}
        note={parent ? `started by ${parent} (${row.ppid})` : row.ppid > 1 ? `started by number ${row.ppid}` : 'started by the system itself'} />
      {identity.data && <Row title="Started" value={formatWhen(identity.data.boot_at + row.start / TICKS_A_SECOND)} />}
      {(row.unit || row.container) && <Row title={row.container ? 'Container' : 'Part of'} note={row.container?.name ?? row.unit} />}
      {!gone && (
        <Keys>
          {canEnd && <Button kind="danger" onClick={end}>End</Button>}
          {canEnd && endedAt !== null && now - endedAt >= FORCE_AFTER_MS && <Button kind="danger" onClick={force}>Force end</Button>}
          {has(nice) && (
            <Button disabled={row.nice >= 19} onClick={() => act(nice, { ...base, nice: Math.min(19, row.nice + 5) }, { vars })}>
              Lower priority
            </Button>
          )}
          {row.own && has('proc.ionice') && <Button onClick={() => act('proc.ionice', { ...base, class: 'idle' }, { vars })}>Lower disk priority</Button>}
          {row.service && level !== 'refuse' && has(service) && <Button onClick={() => act(service, { unit: row.service!.unit, op: 'stop' })}>Stop its service instead</Button>}
          {row.container && has('container.op') && (
            <Button onClick={() => act('container.op', { id: row.container!.id, op: 'stop' }, { vars: { name: row.container!.name } })}>
              Stop its container instead
            </Button>
          )}
        </Keys>
      )}
    </Sheet>
  );
}

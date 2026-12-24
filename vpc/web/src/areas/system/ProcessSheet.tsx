import { useState } from 'react';
import { Button, formatBytes, formatWhen, Row, Sheet, useAct, usePc, useTopic } from '../../core/index.ts';
import css from './system.module.css';
import type { Identity, ProcRow, Procs } from './types.ts';
import { useNow } from './useNow.ts';

const FORCE_AFTER_MS = 5000;
const TICKS_A_SECOND = 100;          // how Linux counts the start of a program

/** What a program is and what can be done with it. A protected one needs the held button, a refused one has no End. */
export function ProcessSheet({ first, onClose }: { first: ProcRow; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const { data } = useTopic<Procs>('procs', { sort: 'cpu', q: String(first.pid), tree: false });
  const identity = useTopic<Identity>('identity');
  const found = data?.rows.find((row) => row.pid === first.pid && row.start === first.start);
  const row = found ?? first;
  const gone = Boolean(data) && !found;
  const [endedAt, setEndedAt] = useState<number | null>(null);
  const now = useNow(endedAt !== null && !gone);
  const [level, why] = row.protect ?? [];
  const base = { pid: row.pid, start: row.start };
  const vars = { name: row.name };

  const end = async (sig: 'term' | 'kill') => {
    const args = { ...base, sig };
    if (level === 'danger') await act('proc.protected', args, { vars: { ...vars, why: why! } });
    else await act(row.own ? 'proc.signal' : 'proc.signal_any', args, { vars });
    if (sig === 'term') setEndedAt(Date.now());
  };

  return (
    <Sheet open onClose={onClose} title={row.name} pc={pc.name} danger={level === 'danger'}>
      {why && <p className={css.why}>{why}</p>}
      {gone && <p className={css.why}>It has ended.</p>}
      <p className={css.command}>{row.cmd ?? 'The command line shows once the PC is unlocked.'}</p>
      <Row title="User" value={row.user} />
      <Row title="Processor" value={`${Math.round(row.cpu)} %`} />
      <Row title="Memory" value={formatBytes(row.rss)} />
      <Row title="Number" note={`started by ${data?.rows.find((other) => other.pid === row.ppid)?.name ?? 'number'} ${row.ppid}`} value={row.pid} />
      {identity.data && <Row title="Started" value={formatWhen(identity.data.boot_at + row.start / TICKS_A_SECOND)} />}
      {(row.unit || row.container) && <Row title={row.container ? 'Container' : 'Part of'} note={row.container?.name ?? row.unit} />}
      {!gone && (
        <div className={css.buttons}>
          {level !== 'refuse' && <Button kind={level === 'danger' ? 'danger' : 'primary'} onClick={() => end('term')}>End</Button>}
          {level !== 'refuse' && endedAt !== null && now - endedAt >= FORCE_AFTER_MS && <Button kind="danger" onClick={() => end('kill')}>Force end</Button>}
          <Button disabled={row.nice >= 19}
            onClick={() => act(row.own ? 'proc.nice' : 'proc.nice_any', { ...base, nice: Math.min(19, row.nice + 5) }, { vars })}>
            Lower priority
          </Button>
          {row.own && <Button onClick={() => act('proc.ionice', { ...base, class: 'idle' }, { vars })}>Lower disk priority</Button>}
          {row.service && (
            <Button onClick={() => act(row.service!.user ? 'svc.user' : 'svc.system', { unit: row.service!.unit, op: 'stop' })}>Stop its service instead</Button>
          )}
          {row.container && (
            <Button onClick={() => act('container.op', { id: row.container!.id, op: 'stop' }, { vars: { name: row.container!.name } })}>
              Stop its container instead
            </Button>
          )}
        </div>
      )}
    </Sheet>
  );
}

import { IconFolder, IconX } from '@tabler/icons-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Button, Empty, formatBytes, Loading, Row, Section, useAct, useBackButton, usePc, useSystem, type VpcError } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { useEnd, useJob } from '../hooks/useJob.ts';
import { keyOf, one, refOf } from '../lib/refs.ts';
import { placeName } from '../transfers/lib/words.ts';
import type { Ref, SizeRow } from '../types/files.ts';
import css from './browse.module.css';

/** How much each folder in here takes, the largest first. The rows come while the PC still counts. */
export function Sizes({ at, root, onOpen, onClose }: { at: Ref; root: boolean; onOpen: (ref: Ref) => void; onClose: () => void }) {
  useBackButton(onClose);
  const pc = usePc();
  const run = useFilesAct(root);
  const act = useAct();
  const end = useEnd(root);
  const { path } = useSystem();
  const [id, setId] = useState<string | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [turn, setTurn] = useState(0);
  const job = useJob<SizeRow>(id);
  const key = keyOf(at);
  const running = !job || job.state === 'running';
  const live = useRef<string | null>(null);
  live.current = running ? id : null;
  useEffect(() => {
    let over = false;
    run('du', one('path', at), { quiet: true }).then((made) => { if (over) end(made.job); else setId(made.job); }, (failed) => { if (!over) setError(failed as VpcError); });
    return () => { over = true; end(live.current); };
  }, [run, end, key, turn]);
  const again = () => { setId(null); setError(null); setTurn(turn + 1); };
  const wrong = error?.msg ?? (job?.state === 'failed' ? job.line : job?.state === 'cancelled' ? 'Stopped. Not every folder was counted.' : '');
  const all = job?.rows ?? [];
  const whole = all.find((row) => row.path === at.path)?.bytes;
  const rows = useMemo(() => all.filter((row) => row.path !== at.path).sort((a, b) => b.bytes - a.bytes), [all, at.path]);
  const most = Math.max(1, whole ?? 0, ...rows.map(({ bytes }) => bytes));
  return (
    <div className={css.body} data-plain>
      <div className={css.finder}>
        <Section title={whole === undefined ? 'Folder sizes' : `${formatBytes(whole)} in ${placeName(pc.name, at.path)}`}
          action={(
            <span className={css.acts}>
              {/* The strip of the app does not show this kind of job: here is the only place to end a long one. */}
              {running && id && <Button kind="plain" label="Stop counting" onClick={() => act(root ? 'job.cancel_root' : 'job.cancel', { id }, { vars: { title: 'counting folder sizes' } })}>Stop</Button>}
              <Button kind="plain" icon={IconX} label="Back to the folder" onClick={onClose} />
            </span>
          )}
          note={wrong ? rows.length > 0 && wrong : running ? 'Still counting' : 'Files that lie here directly are only in the sum. Other disks do not count.'}>
          {rows.map((row) => (
            <Row key={row.path_b ?? row.path} icon={IconFolder} title={path.name(row.path)} value={<span className={css.amount}>{formatBytes(row.bytes)}</span>} onClick={() => onOpen(refOf(row.path, row.path_b))}
              note={<span className={css.share} style={{ display: 'block' }}><i style={{ width: `${(row.bytes / most) * 100}%` }} /></span>} />
          ))}
          {!rows.length && (running && !error ? <Loading count={5} /> : <Empty text={wrong || 'No folder in here.'} action={wrong && <Button onClick={again}>Try again</Button>} />)}
        </Section>
      </div>
    </div>
  );
}

import { IconFolder, IconX } from '@tabler/icons-react';
import { useEffect, useMemo, useState } from 'react';
import { Button, Empty, formatBytes, Loading, Row, Section, useSystem, type VpcError } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { useJob } from '../hooks/useJob.ts';
import { keyOf, one, refOf } from '../lib/refs.ts';
import type { Ref, SizeRow } from '../types/files.ts';
import css from './browse.module.css';

/** How much each folder in here takes, the largest first. The rows come while the PC still counts. */
export function Sizes({ at, root, onOpen, onClose }: { at: Ref; root: boolean; onOpen: (ref: Ref) => void; onClose: () => void }) {
  const run = useFilesAct(root);
  const { path } = useSystem();
  const [id, setId] = useState<string | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const job = useJob<SizeRow>(id);
  const key = keyOf(at);
  useEffect(() => {
    let over = false;
    run('du', one('path', at), { quiet: true }).then((made) => { if (!over) setId(made.job); }, (failed) => { if (!over) setError(failed as VpcError); });
    return () => { over = true; };
  }, [run, key]);
  const running = !job || job.state === 'running';
  const all = job?.rows ?? [];
  const whole = all.find((row) => row.path === at.path)?.bytes;
  const rows = useMemo(() => all.filter((row) => row.path !== at.path).sort((a, b) => b.bytes - a.bytes), [all, at.path]);
  const most = whole ?? Math.max(1, ...rows.map(({ bytes }) => bytes));
  return (
    <div className={css.body} data-plain>
      <div className={css.finder}>
        <Section title={whole === undefined ? 'Folder sizes' : `${formatBytes(whole)} in ${path.name(at.path)}`} action={<Button kind="plain" icon={IconX} label="Back to the folder" onClick={onClose} />}
          note={error?.msg ?? (job?.state === 'failed' ? job.line : running ? 'Still counting' : 'Files that lie here directly are only in the sum. Other disks do not count.')}>
          {rows.map((row) => (
            <Row key={row.path_b ?? row.path} icon={IconFolder} title={path.name(row.path)} value={formatBytes(row.bytes)} onClick={() => onOpen(refOf(row.path, row.path_b))}
              note={<span className={css.share} style={{ display: 'block' }}><i style={{ width: `${(row.bytes / most) * 100}%` }} /></span>} />
          ))}
          {!rows.length && (running && !error ? <Loading count={5} /> : <Empty text="No folder in here." />)}
        </Section>
      </div>
    </div>
  );
}

import { IconPlayerStop, IconSearch, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Empty, Loading, SearchField, Segmented, useAct, useSystem, VirtualList, VpcError } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { useJob } from '../hooks/useJob.ts';
import { one, refOf } from '../lib/refs.ts';
import { iconOf, noteOf } from '../lib/words.ts';
import type { FoundRow, Item, Ref } from '../types/files.ts';
import css from './browse.module.css';
import entry from './entry.module.css';

type In = 'names' | 'content';

/** Looks through this folder and everything below it. The PC does it as a job; its rows come while it works. */
export function Find({ at, root, onOpen, onClose }: { at: Ref; root: boolean; onOpen: (item: Item) => void; onClose: () => void }) {
  const run = useFilesAct(root);
  const act = useAct();
  const { path } = useSystem();
  const [q, setQ] = useState('');
  const [where, setWhere] = useState<In>('names');
  const [id, setId] = useState<string | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const job = useJob<FoundRow>(id);
  const start = async (inside: In = where) => {
    if (!q.trim()) return;
    setId(null);
    setError(null);
    try { setId((await run('search', { ...one('root', at), q: q.trim(), content: inside === 'content' }, { quiet: true })).job); } catch (failed) { setError(failed as VpcError); }
  };
  const running = Boolean(id) && (!job || job.state === 'running');
  const rows = job?.rows ?? [];
  const below = (full: string) => { const start_ = path.join(at.path, ''); return full.startsWith(start_) ? full.slice(start_.length) : full; };
  return (
    <>
      <div className={css.finder}>
        <div className={css.query}>
          <SearchField autoFocus value={q} onChange={setQ} onSubmit={() => void start()} placeholder={`Search in ${path.name(at.path)}`} />
          {running ? <Button icon={IconPlayerStop} label="Stop" onClick={() => act(root ? 'job.cancel_root' : 'job.cancel', { id }, { vars: { title: job?.title ?? 'the search' } })} />
            : <Button kind="primary" icon={IconSearch} label="Start the search" disabled={!q.trim()} onClick={() => start()} />}
          <Button kind="plain" icon={IconX} label="Back to the folder" onClick={onClose} />
        </div>
        <Segmented<In> label="Where to look" value={where} options={[{ v: 'names', label: 'Names' }, { v: 'content', label: 'Content' }]}
          onChange={(next) => { setWhere(next); if (id) void start(next); }} />
      </div>
      <div className={css.body} data-plain={!rows.length || undefined}>
        {rows.length > 0 && (
          <VirtualList items={rows} rowHeight={60} label="Found" keyOf={(row, i) => `${row.path_b ?? row.path} ${row.line ?? ''} ${i}`} render={(row) => {
            const name = path.name(row.path);
            const Icon = iconOf(name, row.type);
            const item: Item = { name, type: row.type, size: row.size, mtime: row.mtime, ref: refOf(row.path, row.path_b) };
            return (
              <div className={entry.entry}>
                <span className={entry.mark} data-type={row.type}><Icon size={22} stroke={1.7} aria-hidden="true" /></span>
                <button type="button" className={entry.open} onClick={() => onOpen(item)}>
                  <span className={entry.name} data-cut title={row.path}>{row.text === undefined ? name : below(row.path)}</span>
                  {row.text === undefined ? <span className={entry.note} data-cut>{[below(path.folder(row.path)), noteOf(item)].filter(Boolean).join(' · ')}</span>
                    : <span className={entry.hit}><span>{row.line}</span> <span className={entry.note} data-cut>{row.text}</span></span>}
                </button>
              </div>
            );
          }} />
        )}
        {!rows.length && running && <Loading count={6} />}
        {!rows.length && !running && (error || job) && <Empty text={error?.msg || (job?.state === 'failed' ? job.line : '') || 'Nothing found.'} />}
      </div>
      {rows.length > 0 && <div className={css.strip} role="status"><p>{running ? `${rows.length} so far` : job?.line || `${rows.length} found`}</p></div>}
    </>
  );
}

import { IconPlayerStop, IconSearch, IconX } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { Button, Empty, Loading, SearchField, Segmented, useAct, useBackButton, usePc, useSystem, VirtualList, VpcError } from '../../../core/index.ts';
import { FileName } from '../../../core/kit/FileName.tsx';
import { useFilesAct } from '../hooks/useFiles.ts';
import { useEnd, useJob } from '../hooks/useJob.ts';
import { one, refOf } from '../lib/refs.ts';
import { iconOf, noteOf } from '../lib/words.ts';
import { placeName } from '../transfers/lib/words.ts';
import type { FoundRow, Item, Ref } from '../types/files.ts';
import css from './browse.module.css';
import entry from './entry.module.css';
import { PathTail } from './PathTail.tsx';

type In = 'names' | 'content';
/** `q` of the registry: str(200). */
const LONGEST = 200;

/** Looks through this folder and everything below it. The PC does it as a job; its rows come while it works. `turn` goes up when something was changed. */
export function Find({ at, root, turn, onOpen, onClose }: { at: Ref; root: boolean; turn: number; onOpen: (item: Item) => void; onClose: () => void }) {
  useBackButton(onClose);
  const { name: pc } = usePc();
  const run = useFilesAct(root);
  const act = useAct();
  const { path } = useSystem();
  const [q, setQ] = useState('');
  const [where, setWhere] = useState<In>('names');
  const [begins, setBegins] = useState(false);                // asked for, and the PC has not named the job yet
  const [id, setId] = useState<string | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const job = useJob<FoundRow>(id);
  const running = begins || (Boolean(id) && (!job || job.state === 'running'));
  const round = useRef(0);
  const live = useRef<string | null>(null);
  live.current = running ? id : null;
  const end = useEnd(root);
  useEffect(() => () => { round.current += 1; end(live.current); }, [end]);
  const start = async (inside: In = where) => {
    const text = q.trim();
    if (!text) return;
    round.current += 1;
    const mine = round.current;
    end(live.current);
    setId(null);
    setError(null);
    if ([...text].length > LONGEST) { setError(new VpcError('bad_args', `A search has at most ${LONGEST} characters.`)); return; }
    setBegins(true);
    try {
      const { job: made } = await run('search', { ...one('root', at), q: text, content: inside === 'content' }, { quiet: true });
      if (mine === round.current) setId(made); else end(made);
    } catch (failed) { if (mine === round.current) setError(failed as VpcError); }
    if (mine === round.current) setBegins(false);
  };
  const stop = () => {
    if (id) return act(root ? 'job.cancel_root' : 'job.cancel', { id }, { vars: { title: 'the search' } });
    round.current += 1;
    return setBegins(false);
  };
  useEffect(() => { if (id) void start(); }, [turn]);        // what was renamed or thrown away must not go on standing in the list
  const rows = job?.rows ?? [];
  const stopped = job?.state === 'cancelled';
  const below = (full: string) => { const start_ = path.join(at.path, ''); return full === at.path ? '' : full.startsWith(start_) ? full.slice(start_.length) : full; };
  return (
    <>
      <div className={css.finder}>
        <div className={css.query}>
          <SearchField autoFocus value={q} onChange={setQ} onSubmit={() => void start()} placeholder={`Search in ${placeName(pc, at.path)}`} />
          {running ? <Button icon={IconPlayerStop} label="Stop" onClick={stop} />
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
            const folder = below(path.folder(row.path));
            const item: Item = { name, type: row.type, size: row.size, mtime: row.mtime, ref: refOf(row.path, row.path_b) };
            return (
              <div className={entry.entry}>
                <span className={entry.mark} data-type={row.type}><Icon size={22} stroke={1.7} aria-hidden="true" /></span>
                <button type="button" className={entry.open} onClick={() => onOpen(item)}>
                  <span className={entry.hit} title={row.path}><span className={entry.name} data-cut><FileName name={name} /></span>{row.text !== undefined && folder && <> <small><PathTail path={folder} /></small></>}</span>
                  {row.text === undefined ? <span className={`${entry.note} ${entry.lies}`}>{folder && <PathTail path={folder} />}<span>{`${folder ? '· ' : ''}${noteOf(item)}`}</span></span>
                    : <span className={entry.hit}><span>{row.line}</span> <span className={entry.note} data-cut>{row.text}</span></span>}
                </button>
              </div>
            );
          }} />
        )}
        {!rows.length && running && <Loading count={6} />}
        {!rows.length && !running && (error || job) && <Empty text={error?.msg || (job?.state === 'failed' ? job.line : '') || (stopped ? 'Nothing found before it was stopped.' : 'Nothing found.')} />}
      </div>
      {rows.length > 0 && <div className={css.strip} role="status"><p>{running ? `${rows.length} so far` : stopped ? `${rows.length} found before it was stopped` : job?.line || `${rows.length} found`}</p></div>}
    </>
  );
}

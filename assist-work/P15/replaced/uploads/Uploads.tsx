import { IconCheck, IconRefresh, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, formatBytes, Sheet, Toggle, usePc, useSystem } from '../../../core/index.ts';
import { brief } from '../lib/refs.ts';
import type { Upload } from '../types/files.ts';
import { answer, clear, retry, stop, useUploads } from '../upload.ts';
import css from './uploads.module.css';

const part = ({ sent, file }: Upload): number => (file.size ? sent / file.size : 1);
const SAYS: Record<Upload['state'], (upload: Upload) => string> = {
  waits: () => 'Waits', runs: (one) => `${formatBytes(one.sent)} of ${formatBytes(one.file.size)}`, again: (one) => `Waits for the line at ${Math.floor(part(one) * 100)} %`,
  taken: () => 'There is already something with that name', done: (one) => formatBytes(one.file.size), failed: (one) => one.error, stopped: () => 'Stopped',
};

/** What goes to this PC, in one line, and all of it a tap away. A name that is taken there is asked about once for all of them. */
export function Uploads() {
  const pc = usePc();
  const { path } = useSystem();
  const uploads = useUploads().filter((upload) => upload.pc === pc.name);
  const [open, setOpen] = useState(false);
  if (!uploads.length) return null;
  const count = (...states: Upload['state'][]) => uploads.filter(({ state }) => states.includes(state)).length;
  const [going, taken, failed] = [count('waits', 'runs', 'again'), uploads.filter(({ state }) => state === 'taken'), count('failed')];
  const now = uploads.find(({ state }) => state === 'runs' || state === 'again');
  const bytes = uploads.reduce(([sent, all], { state, sent: has, file }) => (state === 'stopped' || state === 'failed' ? [sent, all] : [sent + has, all + file.size]), [0, 0]);
  const says = going ? `${now ? SAYS[now.state](now) : 'Waits'}` : failed ? `${failed} did not arrive` : `${count('done')} arrived`;
  return (
    <div className={css.uploads}>
      <button type="button" className={css.line} onClick={() => setOpen(true)} style={{ '--done': `${bytes[1] ? (bytes[0] / bytes[1]) * 100 : 100}%` } as React.CSSProperties}>
        <span className={css.what}><b data-cut>{going ? `Upload ${now?.name ?? ''}` : 'Uploads'}</b>{going > 1 && <span>{`and ${going - 1} more`}</span>}</span>
        <span className={css.says} role="status">{says}</span>
      </button>
      {!going && !taken.length && <Button kind="plain" icon={IconX} label="Clear the list of uploads" onClick={clear} />}
      <Sheet open={open} onClose={() => setOpen(false)} title="Uploads" pc={pc.name} actions={going === 0 && <Button onClick={() => { clear(); setOpen(false); }}>Clear the list</Button>}>
        <ul className={css.list}>
          {uploads.map((upload) => (
            <li key={upload.id}>
              <span className={css.name}>{upload.name}<small>{[path.name(upload.dir.path), SAYS[upload.state](upload)].join(' · ')}</small></span>
              {upload.state === 'done' && <IconCheck size={20} stroke={2} role="img" aria-label="Arrived" />}
              {(upload.state === 'failed' || upload.state === 'stopped') && <Button kind="plain" icon={IconRefresh} label={`Try ${upload.name} again`} onClick={() => retry(upload.id)} />}
              {['waits', 'runs', 'again', 'taken'].includes(upload.state) && <Button kind="plain" icon={IconX} label={`Stop ${upload.name}`} onClick={() => stop(upload.id)} />}
              {(upload.state === 'runs' || upload.state === 'again') && <progress className={css.progress} value={part(upload)} aria-label={upload.name} />}
            </li>
          ))}
        </ul>
      </Sheet>
      {taken.length > 0 && <Taken key={taken[0].id} uploads={taken} />}
    </div>
  );
}

/** "Keep both" stands first, because nothing is lost with it. */
function Taken({ uploads }: { uploads: Upload[] }) {
  const pc = usePc();
  const { path } = useSystem();
  const [all, setAll] = useState(true);
  const [first] = uploads;
  const say = (how: 'both' | 'replace' | 'skip') => answer((all ? uploads : [first]).map(({ id }) => id), how);
  return (
    <Sheet open onClose={() => say('skip')} title={`${brief(first.name)} is there already`} pc={pc.name} actions={(
      <>
        <Button onClick={() => say('skip')}>Skip</Button>
        <Button kind="danger" onClick={() => say('replace')}>Replace</Button>
        <Button kind="primary" autoFocus onClick={() => say('both')}>Keep both</Button>
      </>
    )}>
      <p>{`In ${path.name(first.dir.path)} there is something with that name. "Keep both" gives the new one a number.`}</p>
      {uploads.length > 1 && <div className={css.all}><span>{`The same for ${uploads.length - 1} more`}</span><Toggle label={`The same for ${uploads.length - 1} more`} checked={all} onChange={setAll} /></div>}
    </Sheet>
  );
}

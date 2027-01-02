import { useEffect, useState } from 'react';
import { Button, formatBytes, Sheet, url, usePc } from '../../../core/index.ts';
import { brief, many } from '../lib/refs.ts';
import type { Item } from '../types/files.ts';
import { Bar } from './Bar.tsx';
import { actOn, VpcError } from './lib/core.ts';
import { canShare, share } from './lib/device.ts';
import { sumOf } from './lib/sum.ts';
import { files as count, sizes } from './lib/words.ts';
import css from './transfers.module.css';

/** All of it lies in the memory of the page before the system takes it over. */
export const MOST = 100 << 20;

const TYPES: Record<string, string> = {
  jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', gif: 'image/gif', webp: 'image/webp', heic: 'image/heic', svg: 'image/svg+xml', mp4: 'video/mp4', mov: 'video/quicktime', webm: 'video/webm',
  mp3: 'audio/mpeg', m4a: 'audio/mp4', wav: 'audio/wav', ogg: 'audio/ogg', pdf: 'application/pdf', txt: 'text/plain', md: 'text/plain', log: 'text/plain', csv: 'text/csv', html: 'text/html', json: 'application/json',
};
const typeOf = (name: string): string => TYPES[name.split('.').at(-1)!.toLowerCase()] ?? 'application/octet-stream';

/** Whether this device would take these files, asked with empty ones of the same names: the button is only there when it does. */
export const canShareThese = (items: Item[]): boolean =>
  items.length > 0 && items.every(({ type }) => type === 'file') && items.reduce((sum, { size }) => sum + size, 0) <= MOST && canShare(items.map(({ name }) => new File([], name, { type: typeOf(name) })));

/** One file into the memory of the page, compared with what the PC says it is. */
async function bring({ ref, name, mtime }: Item, pc: string, root: boolean, signal: AbortSignal, tell: (bytes: number) => void): Promise<File> {
  const { url: path } = await actOn(pc, root ? 'rfiles.download' : 'files.download', many([ref]));
  const answer = await fetch(`${url(pc, path)}${root ? '' : '?sum=1'}`, { signal, cache: 'no-store' });
  if (!answer.ok || !answer.body) throw new VpcError('failed', `${name} did not come through.`);
  const parts: BlobPart[] = [];
  for (const reader = answer.body.getReader(); ;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value as BlobPart);
    tell(value.length);
  }
  const file = new File(parts, name, { type: typeOf(name), lastModified: mtime * 1000 });
  const sum = answer.headers.get('X-Sum');
  if (sum && await sumOf(file, signal) !== sum) throw new VpcError('failed', `${name} arrived damaged.`);
  return file;
}

/** Hands files of the PC to another app of this device; on an iPhone that is the way into Photos and Files. First they come here, then he taps: a browser opens the sheet of the system only for a fresh tap. */
export function ShareOut({ items, root, onClose }: { items: Item[]; root: boolean; onClose: () => void }) {
  const pc = usePc();
  const [round, setRound] = useState(0);
  const [came, setCame] = useState(0);
  const [files, setFiles] = useState<File[] | null>(null);
  const [error, setError] = useState('');
  const size = items.reduce((sum, item) => sum + item.size, 0);
  useEffect(() => {
    const cut = new AbortController();
    setCame(0);
    setError('');
    void (async () => {
      const ready: File[] = [];
      try {
        for (const item of items) ready.push(await bring(item, pc.name, root, cut.signal, (bytes) => setCame((old) => old + bytes)));
        if (!cut.signal.aborted) setFiles(ready);
      } catch (failed) { if (!cut.signal.aborted) setError(failed instanceof VpcError && failed.msg ? failed.msg : 'The line broke.'); }
    })();
    return () => cut.abort();
  }, [items, root, pc.name, round]);
  const hand = async () => {
    try { await share(files!); onClose(); } catch (failed) { if ((failed as DOMException).name !== 'AbortError') setError('This device did not take them. Download them instead.'); }
  };
  // A name that would not fit into the title stands whole below it.
  const listed = items.length > 1 || brief(items[0].name) !== items[0].name;
  return (
    <Sheet open onClose={onClose} title={listed ? `Share ${count(items.length)}` : `Share ${items[0].name}`} pc={pc.name}
      actions={error && !files ? <Button kind="primary" onClick={() => setRound(round + 1)}>Try again</Button> : <Button kind="primary" disabled={!files} onClick={hand}>Share…</Button>}>
      {listed && <ul className={css.names}>{items.slice(0, 5).map(({ name, ref }) => <li key={ref.b ?? ref.path}>{name}</li>)}{items.length > 5 && <li>{`and ${items.length - 5} more`}</li>}</ul>}
      {!files && !error && <Bar part={size ? Math.min(1, came / size) : 1} label="On the way to this device" />}
      <p className={css.says} role={error ? 'alert' : undefined}>{error || (files ? `${formatBytes(size)}, ready` : sizes(came, size))}</p>
    </Sheet>
  );
}

import { useEffect, useState } from 'react';
import { formatBytes, formatWhen, Loading, Sheet, usePc, type VpcError } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { one } from '../lib/refs.ts';
import type { Item, Stat } from '../types/files.ts';
import css from './actions.module.css';

const KINDS = { dir: 'Folder', file: 'File', link: 'Link', other: 'Device, socket or pipe' };

export function StatSheet({ item, root, onClose }: { item: Pick<Item, 'name' | 'ref'>; root: boolean; onClose: () => void }) {
  const pc = usePc();
  const run = useFilesAct(root);
  const [stat, setStat] = useState<Stat | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { run('stat', one('path', item.ref), { quiet: true }).then(setStat, (failed: VpcError) => setError(failed.msg)); }, [run, item]);
  const may = stat && ([['read', stat.can_read], ['change', stat.can_write]] as const).filter(([, can]) => can).map(([word]) => word).join(' and ');
  const rows: [string, string | undefined][] = stat ? [
    ['Path', stat.path], ['Kind', stat.type === 'file' ? stat.mime : KINDS[stat.type]], ['Leads to', stat.target],
    ['Size', stat.type === 'file' ? `${formatBytes(stat.size)} (${stat.size.toLocaleString('en-GB')} bytes)` : undefined], ['Changed', stat.mtime ? formatWhen(stat.mtime) : undefined],
    ['Owner', stat.owner], ['Group', stat.group], ['Permissions', stat.mode], ['You may', may || 'neither read nor change it'],
  ] : [];
  return (
    <Sheet open onClose={onClose} title={item.name || '/'} pc={pc.name}>
      <i className={css.whole} hidden />
      {error ? <p role="alert" className={css.wrong}>{error}</p> : !stat ? <Loading count={4} /> : (
        <dl className={css.facts}>{rows.filter(([, value]) => value).map(([word, value]) => <div key={word}><dt>{word}</dt><dd>{value}</dd></div>)}</dl>
      )}
    </Sheet>
  );
}

import { useEffect, useState } from 'react';
import { Button, Loading, Sheet, Toggle, usePc, type VpcError } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { brief, countOf, many, nameOf, one } from '../lib/refs.ts';
import type { Stat } from '../types/files.ts';
import { useTyped } from './DeleteSheet.tsx';
import type { ItemsProps } from './Dialogs.tsx';
import css from './actions.module.css';

const WHO = ['Owner', 'Group', 'Others'];
const MAY = [['Read', 4], ['Write', 2], ['Run', 1]] as const;

/** Who may read, write and run it. It begins with what the first one has. */
export function ModeSheet({ items, root, onClose, onDone, onFail }: ItemsProps) {
  const pc = usePc();
  const run = useFilesAct(root);
  const [mode, setMode] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [below, setBelow] = useState(false);
  const typed = useTyped(items, below);
  const folder = items.some(({ type }) => type === 'dir');
  useEffect(() => { run('stat', one('path', items[0].ref), { quiet: true }).then((found: Stat) => setMode(found.mode), (failed: VpcError) => setError(failed.msg)); }, [run, items]);
  const good = mode !== null && /^[0-7]{3,4}$/.test(mode);
  const bits = good ? parseInt(mode, 8) : 0;
  const flip = (who: number, bit: number) => setMode((bits ^ (bit << ((2 - who) * 3))).toString(8).padStart(4, '0'));
  const save = async () => {
    try {
      await run('chmod', { ...many(items.map(({ ref }) => ref)), mode, recursive: below, ...typed.args }, { vars: { n: countOf(items) } });
      onDone();
    } catch (failed) { onFail(failed, items); throw failed; }
  };
  return (
    <Sheet open onClose={onClose} title={`Permissions of ${brief(countOf(items))}`} pc={pc.name} danger={root}
      actions={<Button kind="primary" disabled={!good || !typed.ready} onClick={save}>Change</Button>}>
      {error ? <p role="alert" className={css.wrong}>{error}</p> : mode === null ? <Loading count={3} /> : (
        <div className={css.form}>
          {items.length > 1 && <p className={css.note}>{`These are the rights of ${nameOf(items[0])}. Change sets them for all ${items.length}.`}</p>}
          <table className={css.rights}>
            <thead><tr><td />{MAY.map(([word]) => <th key={word} scope="col">{word}</th>)}</tr></thead>
            <tbody>
              {WHO.map((who, row) => (
                <tr key={who}>
                  <th scope="row">{who}</th>
                  {MAY.map(([word, bit]) => <td key={word}><Toggle label={`${who}: ${word}`} checked={Boolean(bits & (bit << ((2 - row) * 3)))} disabled={!good} onChange={() => flip(row, bit)} /></td>)}
                </tr>
              ))}
            </tbody>
          </table>
          <label>As a number
            <input value={mode} inputMode="numeric" maxLength={4} autoComplete="off" aria-invalid={!good || undefined} onChange={(event) => setMode(event.target.value)} />
          </label>
          {folder && <div className={css.switch}><span>Everything inside too</span><Toggle label="Everything inside too" checked={below} onChange={setBelow} /></div>}
          {folder && good && (bits & 0o500) !== 0o500 && <p className={css.note} role="status">Without Read and Run for its owner a folder does not open.</p>}
          {typed.field}
        </div>
      )}
    </Sheet>
  );
}

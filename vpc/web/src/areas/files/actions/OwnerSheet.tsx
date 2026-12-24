import { useEffect, useState } from 'react';
import { Button, Loading, Sheet, Toggle, useAct, usePc, type VpcError } from '../../../core/index.ts';
import { countOf, many, one } from '../lib/refs.ts';
import type { Stat } from '../types/files.ts';
import { useTyped } from './DeleteSheet.tsx';
import type { ItemsProps } from './Dialogs.tsx';
import css from './actions.module.css';

/** To whom it belongs: only root may change that. */
export function OwnerSheet({ items, onClose, onDone, onFail }: ItemsProps) {
  const pc = usePc();
  const act = useAct();
  const [now, setNow] = useState<{ owner: string; group: string } | null>(null);
  const [error, setError] = useState('');
  const [below, setBelow] = useState(false);
  const typed = useTyped(items, below);
  useEffect(() => {
    act('rfiles.stat', one('path', items[0].ref), { quiet: true }).then(({ owner, group }: Stat) => setNow({ owner, group }), (failed: VpcError) => setError(failed.msg));
  }, [act, items]);
  const save = async () => {
    try {
      await act('rfiles.chown', { ...many(items.map(({ ref }) => ref)), ...now, recursive: below, ...typed.args }, { vars: { n: countOf(items) } });
      onDone();
    } catch (failed) { onFail(failed, items); throw failed; }
  };
  return (
    <Sheet open danger onClose={onClose} title="Owner and group" pc={pc.name}
      actions={<Button kind="primary" disabled={!now?.owner || !now.group || !typed.ready} onClick={save}>Change</Button>}>
      {error ? <p role="alert" className={css.wrong}>{error}</p> : !now ? <Loading count={2} /> : (
        <div className={css.form}>
          {(['owner', 'group'] as const).map((key) => (
            <label key={key}>{key === 'owner' ? 'Owner' : 'Group'}
              <input value={now[key]} maxLength={64} autoComplete="off" autoCapitalize="off" autoCorrect="off" spellCheck={false} onChange={(event) => setNow({ ...now, [key]: event.target.value.trim() })} />
            </label>
          ))}
          {items.some(({ type }) => type === 'dir') && <div className={css.switch}><span>Everything inside too</span><Toggle label="Everything inside too" checked={below} onChange={setBelow} /></div>}
          {typed.field}
        </div>
      )}
    </Sheet>
  );
}

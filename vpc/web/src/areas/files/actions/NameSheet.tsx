import { useState, type FormEvent } from 'react';
import { Button, Sheet, usePc, useSystem, VpcError } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { one, within } from '../lib/refs.ts';
import type { Item, Ref } from '../types/files.ts';
import css from './actions.module.css';

/** The name of a new folder, or another one for `item`. Never over something that is there. */
export function NameSheet({ at, root, item, onClose, onDone }: { at: Ref; root: boolean; item?: Item; onClose: () => void; onDone: () => void }) {
  const pc = usePc();
  const { path } = useSystem();
  const run = useFilesAct(root);
  const [name, setName] = useState(item?.name ?? '');
  const [wrong, setWrong] = useState('');
  const [busy, setBusy] = useState(false);
  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || !name || name === item?.name) return;
    if (!path.validName(name)) { setWrong(`${pc.name} does not take that name.`); return; }
    setBusy(true);
    try {
      if (item) await run('rename', { ...one('path', item.ref), name }, { quiet: true });
      else await run('mkdir', one('path', within(at, { name }, path)), { quiet: true });
      onDone();
    } catch (failed) {
      setBusy(false);
      setWrong(failed instanceof VpcError ? failed.msg || `${pc.name} did not answer.` : String(failed));
    }
  };
  return (
    <Sheet open onClose={onClose} title={item ? 'Rename' : 'New folder'} pc={pc.name}>
      <form className={css.form} onSubmit={save}>
        <label>Name
          <input data-autofocus value={name} autoComplete="off" autoCapitalize="off" autoCorrect="off" spellCheck={false} aria-invalid={Boolean(wrong) || undefined}
            // The ending mostly stays: what stands before it is marked.
            onFocus={({ target }) => { const dot = item?.type === 'dir' ? -1 : name.lastIndexOf('.'); target.setSelectionRange(0, dot > 0 ? dot : name.length); }}
            onChange={(event) => { setName(event.target.value); setWrong(''); }} />
        </label>
        {wrong && <p role="alert" className={css.wrong}>{wrong}</p>}
        <Button submit wide kind="primary" busy={busy} disabled={!name || name === item?.name}>{item ? 'Rename' : 'Create'}</Button>
      </form>
    </Sheet>
  );
}

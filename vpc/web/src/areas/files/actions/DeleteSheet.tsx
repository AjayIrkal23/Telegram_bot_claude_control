import { useState } from 'react';
import { Button, Sheet, usePc } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { countOf, many } from '../lib/refs.ts';
import type { ItemsProps } from './Dialogs.tsx';
import css from './actions.module.css';

/** Characters that no keyboard has: there the name stands in the field already, or it could never be deleted. */
const UNTYPABLE = /[\ufffd\p{C}]/u;

/** The PC wants the name of the first folder among them typed. The held button of the registry comes after it. */
export function useTyped(items: ItemsProps['items'], needed: boolean) {
  const folder = needed ? items.find(({ type }) => type === 'dir') : undefined;
  const [typed, setTyped] = useState(folder && UNTYPABLE.test(folder.name) ? folder.name : '');
  return {
    ready: !folder || typed === folder.name, args: folder ? { typed } : {},
    field: folder && (
      <label>{`Type ${folder.name} to confirm`}
        <input value={typed} autoComplete="off" autoCapitalize="off" autoCorrect="off" spellCheck={false} onChange={(event) => setTyped(event.target.value)} />
      </label>
    ),
  };
}

export function DeleteSheet({ items, root, onClose, onDone, onFail }: ItemsProps) {
  const pc = usePc();
  const run = useFilesAct(root);
  const typed = useTyped(items, true);
  const n = countOf(items);
  const remove = async () => {
    try { await run('delete', { ...many(items.map(({ ref }) => ref)), ...typed.args }, { vars: { n } }); onDone(); } catch (failed) { onFail(failed, items); throw failed; }
  };
  return (
    <Sheet open danger onClose={onClose} title="Delete for good" pc={pc.name}
      actions={<><Button onClick={onClose}>Cancel</Button><Button kind="danger" disabled={!typed.ready} onClick={remove}>Delete</Button></>}>
      <form className={css.form} onSubmit={(event) => { event.preventDefault(); if (typed.ready) void remove().catch(() => {}); }}>
        <ul className={css.names}>{items.slice(0, 5).map(({ name, ref }) => <li key={ref.b ?? ref.path}>{name}</li>)}{items.length > 5 && <li>{`and ${items.length - 5} more`}</li>}</ul>
        <p className={css.note}>It does not go to the trash. Nothing brings it back.</p>
        {typed.field}
      </form>
    </Sheet>
  );
}

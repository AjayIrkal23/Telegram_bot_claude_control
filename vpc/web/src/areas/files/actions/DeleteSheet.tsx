import { useState } from 'react';
import { Button, Sheet, usePc, VpcError } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { countOf, many, nameOf } from '../lib/refs.ts';
import type { ItemsProps } from './Dialogs.tsx';
import css from './actions.module.css';

/** What no keyboard has and what nobody sees, as two spaces in a row: there the name stands in the field already, or it could never be deleted. */
const UNTYPABLE = /[\ufffd\p{C}]|[^\S ]|^ | $| {2}/u;
/** As the PC compares them: a folder from a Mac has its é in two pieces, which no keyboard types. */
const equal = (one: string, other: string) => one.normalize('NFC') === other.normalize('NFC');

/** The PC wants the name of the first folder among them typed. The held button of the registry comes after it. */
export function useTyped(items: ItemsProps['items'], needed: boolean) {
  // The first one for the PC: it gets the names that are no text after the others (`many`).
  const folders = needed ? items.filter(({ type }) => type === 'dir') : [];
  const folder = folders.find(({ ref }) => !ref.b) ?? folders[0];
  const [said, setSaid] = useState<string | null>(null);
  const name = said ?? folder?.name ?? null;
  const [own, setTyped] = useState<string | null>(null);
  const typed = own ?? (name && UNTYPABLE.test(name) ? name : '');
  return {
    ready: name === null || equal(typed, name), args: name === null ? {} : { typed },
    /** The PC wants another name: the folder that was the first one here is gone, in the trash for example, where the next one could not go. */
    heard: (failed: unknown) => { if (failed instanceof VpcError && failed.extra.reason === 'typed') { setSaid(String(failed.extra.name)); setTyped(null); } },
    field: name !== null && (
      <label>{`Type ${name} to confirm`}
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
    try { await run('delete', { ...many(items.map(({ ref }) => ref)), ...typed.args }, { vars: { n } }); onDone(); } catch (failed) { typed.heard(failed); onFail(failed, items); throw failed; }
  };
  return (
    <Sheet open danger onClose={onClose} title="Delete for good" pc={pc.name}
      actions={<><Button onClick={onClose}>Cancel</Button><Button kind="danger" disabled={!typed.ready} onClick={remove}>{`Delete on ${pc.name}`}</Button></>}>
      <form className={css.form} onSubmit={(event) => { event.preventDefault(); if (typed.ready) void remove().catch(() => {}); }}>
        <ul className={css.names}>{items.slice(0, 5).map((item) => <li key={item.ref.b ?? item.ref.path}>{nameOf(item)}</li>)}{items.length > 5 && <li>{`and ${items.length - 5} more`}</li>}</ul>
        <p className={css.note}>It does not go to the trash. Nothing brings it back.</p>
        {typed.field}
      </form>
    </Sheet>
  );
}

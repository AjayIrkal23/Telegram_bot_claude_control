import { useState, type FormEvent } from 'react';
import { Button, go, Row, Section, Sheet, useAct, useSession, useSystem } from '../../../core/index.ts';
import { copyText } from '../../terminal/lib/copy.ts';
import type { Naming } from '../types/naming.ts';
import type { Item, Work } from '../types/page.ts';
import { asError } from '../work/error.ts';
import css from './project.module.css';

/** What can be done with an entry of the tree: the actions of the Files tab, and what only the editor has. */
export function EntrySheet({ work, entry, onClose }: { work: Work; entry: Item; onClose: () => void }) {
  const { desk, ask, git, room, terminalIn } = work;
  const act = useAct();
  const { actions } = useSession();
  const { path, terminal } = useSystem();
  const isFolder = entry.type === 'dir';
  const folder = isFolder ? entry.path : path.folder(entry.path);
  const plain = !entry.b;                       // a name that is no text cannot be given back to the PC as one
  const whole = entry.path === work.project?.root;
  const then = (what: () => unknown) => () => { onClose(); return what(); };
  const name = (kind: 'file' | 'folder') => () => ask({ kind: 'name', for: kind, at: folder });
  const trash = async () => {
    await act('files.trash', { items: [entry.path] }, { vars: { n: entry.name } });
    desk.stir.ring();
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={entry.name} pc={desk.pc}>
      <Section>
        {!isFolder && plain && room !== 'phone' && desk.files.some(({ path: open }) => open !== entry.path) && <Row title="Open beside" onClick={then(() => { work.setDiff(null); desk.openBeside(entry.path); })} />}
        {!isFolder && plain && git?.root && <Row title="What changed since the last commit" onClick={then(() => work.setDiff({ path: entry.path, base: 'head' }))} />}
        {plain && actions.has('code.save') && <Row title="New file here" onClick={name('file')} />}
        {plain && actions.has('files.mkdir') && <Row title="New folder here" onClick={name('folder')} />}
        {/* Where the tree stands in a sheet it comes back with it: closed, there would be nothing to read the folder into. */}
        {whole && <Row title="Read the folder again" onClick={() => { desk.stir.ring(); ask(room === 'wide' && desk.kept.side ? null : { kind: 'side' }); }} />}
        {plain && !whole && actions.has('files.rename') && <Row title="Rename" onClick={() => ask({ kind: 'name', for: 'rename', at: path.folder(entry.path), item: entry })} />}
        {plain && terminalIn && <Row title={`${terminal} here`} onClick={then(() => terminalIn(folder))} />}
        <Row title="Copy the path" note={entry.path} onClick={then(() => copyText(entry.path, 'Copied the path.'))} />
        <Row title="Show in Files" onClick={then(() => go([desk.pc, 'files', 'at', folder]))} />
        {plain && !whole && actions.has('files.trash') && <Row title="Move to the trash" danger onClick={trash} />}
      </Section>
    </Sheet>
  );
}

const TITLES = { file: 'New file', folder: 'New folder', rename: 'Rename' };

/** A new file is made on the PC at once, empty, and never over one that is there. */
export function NameSheet({ work, over, onClose }: { work: Work; over: Naming; onClose: () => void }) {
  const { desk } = work;
  const act = useAct();
  const { path } = useSystem();
  const { for: kind, at, item } = over;
  const [name, setName] = useState(over.typed ?? item?.name ?? '');
  const [wrong, setWrong] = useState('');
  const [busy, setBusy] = useState(false);
  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || !name || name === item?.name) return;
    if (!path.validName(name)) { setWrong(`${desk.pc} does not take that name.`); return; }
    const full = path.join(at, name);
    const held = kind === 'rename' ? desk.holds(item!.path, full) : undefined;
    if (held) { setWrong(`${path.name(held.path)} is open with text that is not saved. Save or close it first.`); return; }
    setBusy(true);
    try {
      if (kind === 'rename') { await act('files.rename', { path: item!.path, name }, { quiet: true }); desk.renamed(item!.path, full); }
      else if (kind === 'folder') await act('files.mkdir', { path: full }, { quiet: true });
      else { await act('code.save', { path: full, text: '', sha256: '' }, { quiet: true }); work.open(full); }
      desk.stir.ring();
      onClose();
    } catch (failed) {
      setBusy(false);
      setWrong(asError(failed).msg || `${desk.pc} did not answer.`);
    }
  };
  return (
    <Sheet open onClose={onClose} title={TITLES[kind]} pc={desk.pc}>
      <form className={css.naming} onSubmit={save}>
        <label>
          <span>{kind === 'rename' ? 'New name' : `Name, in ${path.name(at)}`}</span>
          <input data-autofocus className={css.field} value={name} autoComplete="off" autoCapitalize="off" autoCorrect="off" spellCheck={false} aria-invalid={Boolean(wrong) || undefined}
            // The ending mostly stays: what stands before it is marked. What he had typed before a lock is not: the next key would take it away.
            onFocus={({ target }) => {
              const dot = item?.type === 'dir' ? -1 : name.lastIndexOf('.');
              if (over.typed === undefined) target.setSelectionRange(0, dot > 0 ? dot : name.length); else target.setSelectionRange(name.length, name.length);
            }}
            onChange={({ target }) => { setName(target.value); setWrong(''); desk.naming = { ...over, typed: target.value }; }} />
        </label>
        {wrong && <p role="alert" className={css.wrong}>{wrong}</p>}
        <Button submit wide kind="primary" busy={busy} disabled={!name || name === item?.name}>{kind === 'rename' ? 'Rename' : 'Create'}</Button>
      </form>
    </Sheet>
  );
}

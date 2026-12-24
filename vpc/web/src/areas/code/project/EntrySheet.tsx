import { IconColumns2, IconCopy, IconFilePlus, IconFolder, IconFolderPlus, IconGitCompare, IconPencil, IconRefresh, IconTerminal2, IconTrash } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { Button, go, Row, Section, Sheet, useAct, useSession, useSystem } from '../../../core/index.ts';
import { copyText } from '../../terminal/lib/copy.ts';
import type { Item, Over, Work } from '../types/page.ts';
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
        {!isFolder && plain && room !== 'phone' && desk.active && <Row icon={IconColumns2} title="Open beside" onClick={then(() => desk.openBeside(entry.path))} />}
        {!isFolder && plain && git?.root && <Row icon={IconGitCompare} title="What changed since the last commit" onClick={then(() => work.setDiff({ path: entry.path, base: 'head' }))} />}
        {plain && actions.has('code.save') && <Row icon={IconFilePlus} title="New file here" onClick={name('file')} />}
        {plain && actions.has('files.mkdir') && <Row icon={IconFolderPlus} title="New folder here" onClick={name('folder')} />}
        {whole && <Row icon={IconRefresh} title="Read the folder again" onClick={then(() => desk.stir.ring())} />}
        {plain && !whole && actions.has('files.rename') && <Row icon={IconPencil} title="Rename" onClick={() => ask({ kind: 'name', for: 'rename', at: path.folder(entry.path), item: entry })} />}
        {plain && terminalIn && <Row icon={IconTerminal2} title={`${terminal} here`} onClick={then(() => terminalIn(folder))} />}
        <Row icon={IconCopy} title="Copy the path" note={entry.path} onClick={then(() => copyText(entry.path, 'Copied the path.'))} />
        <Row icon={IconFolder} title="Show in Files" onClick={then(() => go([desk.pc, 'files', 'at', folder]))} />
        {plain && !whole && actions.has('files.trash') && <Row icon={IconTrash} title="Move to the trash" danger onClick={trash} />}
      </Section>
    </Sheet>
  );
}

const TITLES = { file: 'New file', folder: 'New folder', rename: 'Rename' };

/** A new file is made on the PC at once, empty, and never over one that is there. */
export function NameSheet({ work, over, onClose }: { work: Work; over: Extract<Over, { kind: 'name' }>; onClose: () => void }) {
  const { desk } = work;
  const act = useAct();
  const { path } = useSystem();
  const { for: kind, at, item } = over;
  const [name, setName] = useState(item?.name ?? '');
  const [wrong, setWrong] = useState('');
  const [busy, setBusy] = useState(false);
  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || !name || name === item?.name) return;
    if (!path.validName(name)) { setWrong(`${desk.pc} does not take that name.`); return; }
    setBusy(true);
    try {
      const full = path.join(at, name);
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
            // The ending mostly stays: what stands before it is marked.
            onFocus={({ target }) => { const dot = item?.type === 'dir' ? -1 : name.lastIndexOf('.'); target.setSelectionRange(0, dot > 0 ? dot : name.length); }}
            onChange={({ target }) => { setName(target.value); setWrong(''); }} />
        </label>
        {wrong && <p role="alert" className={css.wrong}>{wrong}</p>}
        <Button submit wide kind="primary" busy={busy} disabled={!name || name === item?.name}>{kind === 'rename' ? 'Rename' : 'Create'}</Button>
      </form>
    </Sheet>
  );
}

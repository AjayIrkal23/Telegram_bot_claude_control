import { useMemo, useRef, useState } from 'react';
import { Button, Loading, Row, Section, Segmented, Sheet, useAct, usePc, useSession, useSystem } from '../../../core/index.ts';
import { note } from '../lib/made.ts';
import { noun } from '../lib/words.ts';
import { shortened } from '../paths/paths.ts';
import { FoldersFailed, useFolders } from './folders.tsx';
import css from './list.module.css';

const FIRST_SIZE = { cols: 80, rows: 24 };             // it takes the size of the window as soon as it is shown
const SHOWN = 30;

/** Opens a terminal and answers with its id. A folder whose name is no text comes as its bytes. */
export function useNewTerminal(): (folder: string | { folder_b?: string; folder?: string } | undefined, root?: boolean, title?: string) => Promise<string> {
  const act = useAct();
  return async (folder, root = false, title) => {
    const where = typeof folder === 'object' ? folder : folder ? { folder } : {};
    const { id } = await act(root ? 'term.root.new' : 'term.new', { ...FIRST_SIZE, ...where, ...(title ? { title } : {}) });
    note(id, root);
    return id;
  };
}

/** Folder, as whom, and a name. The folders used last stand on top, then the projects; any other path is typed. */
export function NewSheet({ root: asked, onDone, onClose }: { root: boolean; onDone: (id: string) => void; onClose: () => void }) {
  const pc = usePc();
  const words = useSystem();
  const { actions } = useSession();
  const make = useNewTerminal();
  const [root, setRoot] = useState(asked);
  const [folder, setFolder] = useState('');
  const [title, setTitle] = useState('');
  const { folders, error, retry } = useFolders();

  const typed = folder.trim().replace(/^~(?=[\\/]|$)/, () => folders?.home ?? '~');        // the list writes his home folder like this, so he may too
  const rows = useMemo(() => {
    const all = [
      ...(folders?.recent ?? []).map((path) => ({ path, name: words.path.name(path) })),
      ...(folders?.home ? [{ path: folders.home, name: 'Home' }] : []),
      ...(folders?.projects ?? []).map(({ name, path }) => ({ path, name })),
    ].filter(({ path }, at, list) => list.findIndex((one) => one.path === path) === at);
    const wanted = typed.toLowerCase();
    return all.some(({ path }) => path === typed) || !wanted ? all : all.filter(({ path, name }) => name.toLowerCase().includes(wanted) || path.toLowerCase().includes(wanted));
  }, [folders, typed, words]);
  // Half a name is no folder: the first that fits is meant.
  const meant = !typed ? undefined : words.path.isAbsolute(typed) ? typed : rows[0]?.path;
  const nowhere = Boolean(typed) && !meant;
  const asking = useRef(false);           // Enter pressed twice is one terminal, and as root one question
  const open = async () => {
    if (asking.current) return;
    asking.current = true;
    try { onDone(await make(meant, root, title.trim() || undefined)); } finally { asking.current = false; }
  };
  return (
    <Sheet open onClose={onClose} title={`New ${noun(words)}`} pc={pc.name} danger={root}
      actions={<Button kind="primary" disabled={nowhere} onClick={open}>Open{meant ? ` in ${words.path.name(meant)}` : ''}</Button>}>
      <form className={css.form} onSubmit={(event) => { event.preventDefault(); void open().catch(() => {}); }}>
        {actions.has('term.root.new') && (
          <Segmented label="As whom" value={root ? 'root' : 'me'} onChange={(who) => setRoot(who === 'root')} options={[{ v: 'me', label: 'As yourself' }, { v: 'root', label: words.asRoot }]} />
        )}
        <label>Folder<input value={folder} onChange={(event) => setFolder(event.target.value)} placeholder="Home, a path or a name" autoComplete="off" autoCapitalize="off" autoCorrect="off"
          spellCheck={false} data-autofocus /></label>
        <label>Name<input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="The folder's name" maxLength={60} autoComplete="off" /></label>
        {/* Without it a browser sends no form that has two fields, and Enter does nothing. */}
        <button type="submit" hidden disabled={nowhere} />
      </form>
      {folders ? (
        <Section>
          {rows.slice(0, SHOWN).map(({ path, name }) => <Row key={path} title={name} note={shortened(path, folders.home)} selected={path === typed} onClick={() => setFolder(shortened(path, folders.home))} />)}
          {!rows.length && <Row title="No folder of that name" note="Type the whole path to open another one." />}
        </Section>
      ) : error ? <FoldersFailed error={error} onRetry={retry} /> : <Loading count={4} />}
    </Sheet>
  );
}

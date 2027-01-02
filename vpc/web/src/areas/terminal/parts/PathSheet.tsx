import { useEffect, useState } from 'react';
import { Button, formatBytes, go, Loading, openOutside, Sheet, useAct, usePc, useSystem, VpcError } from '../../../core/index.ts';
import { copyText } from '../lib/copy.ts';
import { hasEditor } from '../lib/kept.ts';
import { whole } from '../paths/paths.ts';
import type { Folders, PathLink } from '../types/term.ts';
import css from './parts.module.css';

/** An address in the output. The whole of it stands here before anything opens, because a program can call a link as it likes. */
export function LinkSheet({ address, onClose }: { address: string; onClose: () => void }) {
  const web = /^https?:\/\//i.test(address);
  return (
    <Sheet open onClose={onClose} title="Link" actions={(
      <>
        <Button onClick={() => { void copyText(address); onClose(); }}>Copy</Button>
        {web && <Button kind="primary" onClick={() => { openOutside(address); onClose(); }}>Open</Button>}
      </>
    )}>
      <p className={css.whole}>{address}</p>
      {!web && <p className={css.note}>Only web addresses open from here.</p>}
    </Sheet>
  );
}

/** Something that a program in the terminal has copied. The clipboard of this device changes only when he says so. */
export function CopiedSheet({ text, onClose }: { text: string; onClose: () => void }) {
  return (
    <Sheet open onClose={onClose} title="A program wants to copy this"
      actions={<Button kind="primary" onClick={() => { void copyText(text); onClose(); }}>Copy</Button>}>
      <pre className={css.copied}>{text}</pre>
    </Sheet>
  );
}

type Stat = { path: string; type: string; size: number };

/** A path in the output: where it leads, whether it is there, and what opens it. */
export function PathSheet({ link, folder, root, onOpen, onClose }: {
  link: PathLink; folder: string; root: boolean; onOpen: (path: string, line?: number, column?: number) => void; onClose: () => void;
}) {
  const pc = usePc();
  const system = useSystem();
  const act = useAct();
  const [stat, setStat] = useState<Stat | null>(null);
  const [path, setPath] = useState('');
  const [error, setError] = useState<VpcError | null>(null);
  useEffect(() => {
    let over = false;
    void (async () => {
      try {
        const home = link.path.startsWith('~') ? ((await act('term.folders', {}, { quiet: true })) as Folders).home : '';
        const full = whole(link.path, folder, home, system);
        if (over) return;
        setPath(full);
        const found = await act(root ? 'rfiles.stat' : 'files.stat', { path: full }, { quiet: true });
        if (!over) setStat(found);
      } catch (failed) { if (!over) setError(failed as VpcError); }
    })();
    return () => { over = true; };
  }, [link]);
  const place = link.line ? `line ${link.line}${link.column ? `, column ${link.column}` : ''}` : '';
  // The Files page lists what it is given, and a file there answers "That is not a folder.": for one, the folder that holds it.
  const show = () => { go([pc.name, 'files', root ? 'root' : 'at', stat?.type === 'dir' ? path : system.path.folder(path)]); onClose(); };
  return (
    <Sheet open onClose={onClose} title={system.path.name(path || link.path)} pc={pc.name} actions={stat && (
      <>
        <Button onClick={show}>Show in Files</Button>
        {stat.type !== 'dir' && hasEditor() && <Button kind="primary" onClick={() => { onOpen(path, link.line, link.column); onClose(); }}>Open in the editor</Button>}
      </>
    )}>
      <p className={css.whole}>{path || link.path}</p>
      {stat && <p className={css.note}>{[stat.type === 'dir' ? 'Folder' : formatBytes(stat.size), place].filter(Boolean).join(' · ')}</p>}
      {error && <p role="alert" className={css.note}>{error.code === 'not_found' ? `There is nothing with that name on ${pc.name}.` : error.msg}</p>}
      {!stat && !error && <Loading count={1} />}
    </Sheet>
  );
}

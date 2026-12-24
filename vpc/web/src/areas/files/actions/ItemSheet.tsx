import {
  IconClipboard, IconCode, IconCopy, IconDeviceDesktop, IconDownload, IconFolderCode, IconFolderOpen, IconFolderSymlink, IconInfoCircle, IconLock, IconPencil, IconPrinter, IconTerminal2,
  IconTrash, IconTrashX, IconUserEdit,
} from '@tabler/icons-react';
import { useState } from 'react';
import { Button, go, Sheet, useAct, usePc, useSession } from '../../../core/index.ts';
import { editorAt, hasEditor } from '../lib/deep.ts';
import { useHere } from '../hooks/useHere.ts';
import { brief, countOf, many } from '../lib/refs.ts';
import { Preview, type Seen } from '../preview/Preview.tsx';
import { useOut } from '../transfers/hooks/useOut.ts';
import type { Ask, Ref } from '../types/files.ts';
import type { ItemsProps } from './Dialogs.tsx';
import css from './actions.module.css';

const PRINTS = /\.(pdf|png|jpe?g|gif|txt|md|log|csv|ps|svg)$/i;

/** What a file looks like, and everything that can be done with it, or with all that he has marked. What this PC cannot do is not there. */
export function ItemSheet({ items, root, onClose, onDone, onFail, onAsk, onEnter }: ItemsProps & { onAsk: (ask: Ask) => void; onEnter: (ref: Ref) => void }) {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const [seen, setSeen] = useState<Seen>('unknown');
  const has = (verb: string) => actions.has(`${root ? 'rfiles' : 'files'}.${verb}`);
  const [first] = items;
  const single = items.length === 1 ? first : null;
  const folder = single?.type === 'dir';
  const file = single && !folder ? single : null;
  const refs = items.map(({ ref }) => ref);
  const here = useHere(first.ref, folder, root, onClose);
  const out = useOut(items, root, onAsk);
  const n = countOf(items);
  const trash = async () => {
    try { await act('files.trash', many(refs), { vars: { n } }); onDone(); } catch (failed) { onFail(failed, items); throw failed; }
  };
  const ask = (kind: Exclude<Ask['kind'], 'folder' | 'mkdir' | 'sort' | 'send' | 'root' | 'over'>) => () => onAsk({ kind, items });
  const edit = () => { onClose(); go(editorAt(pc.name, first.ref, root)); };
  return (
    <Sheet open wide={Boolean(file)} onClose={onClose} title={brief(n)} pc={pc.name} danger={root}>
      {file && <Preview item={file} root={root} onSeen={setSeen} />}
      <div className={css.actions}>
        {folder && <Button icon={IconFolderOpen} onClick={() => { onClose(); onEnter(first.ref); }}>Open</Button>}
        {folder && !root && hasEditor() && <Button icon={IconFolderCode} onClick={edit}>Open as a project</Button>}
        {out.download && <Button kind={file ? 'primary' : 'soft'} icon={IconDownload} onClick={out.download}>Download</Button>}
        {out.share && <Button onClick={out.share}>Share…</Button>}
        {out.chat && <Button onClick={async () => { await out.chat!(); onClose(); }}>Send to chat</Button>}
        {out.over.map(({ pc: name, go: copy }) => <Button key={name} onClick={() => { onClose(); copy(); }}>{`Copy to ${name}`}</Button>)}
        {file && seen === 'text' && hasEditor() && <Button icon={IconCode} onClick={edit}>Edit</Button>}
        {single && has('rename') && <Button icon={IconPencil} onClick={ask('rename')}>Rename</Button>}
        {has('move') && <Button icon={IconFolderSymlink} onClick={ask('move')}>Move</Button>}
        {has('copy') && <Button icon={IconCopy} onClick={ask('copy')}>Copy</Button>}
        {has('trash') && <Button icon={IconTrash} onClick={trash}>Trash</Button>}
        {single && here.open && <Button icon={IconTerminal2} onClick={here.open}>{here.word}</Button>}
        {single && here.copy && <Button icon={IconClipboard} onClick={here.copy}>Copy path</Button>}
        {/* These two take a path as text, so a name that is no text is out of their reach. */}
        {single && !root && !first.ref.b && actions.has('apps.open') && <Button icon={IconDeviceDesktop} onClick={() => act('apps.open', { target: first.ref.path })}>{`Open on ${pc.name}`}</Button>}
        {file && !root && PRINTS.test(file.name) && actions.has('print.file') && <Button icon={IconPrinter} onClick={ask('print')}>Print</Button>}
        {has('chmod') && <Button icon={IconLock} onClick={ask('mode')}>Permissions</Button>}
        {root && actions.has('rfiles.chown') && <Button icon={IconUserEdit} onClick={ask('owner')}>Owner</Button>}
        {single && has('stat') && <Button icon={IconInfoCircle} onClick={ask('stat')}>Properties</Button>}
        {has('delete') && <Button kind="danger" icon={IconTrashX} onClick={ask('delete')}>Delete for good</Button>}
      </div>
    </Sheet>
  );
}

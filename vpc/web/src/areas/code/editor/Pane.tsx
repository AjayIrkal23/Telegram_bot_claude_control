import { IconFileOff } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Empty, ErrorState, formatBytes, go, Loading, useAct, useSession, useSystem } from '../../../core/index.ts';
import type { Ask, Typing } from '../types/page.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import { Editor } from './Editor.tsx';
import css from './editor.module.css';
import { late } from './late.ts';
import { Trouble } from './Trouble.tsx';

/** One file: its text, or why there is none and what can be done instead. */
export function Pane({ desk, file, focused, ask, onTyping }: { desk: Desk; file: OpenFile; focused: boolean; ask: Ask; onTyping: (typing: Typing) => void }) {
  const { path } = useSystem();
  const name = path.name(file.path);
  return (
    <section className={css.pane} aria-label={name} data-root={file.root || undefined} data-focused={focused || undefined}>
      {file.phase === 'open' ? (
        <>
          <Trouble desk={desk} file={file} name={name} ask={ask} />
          <div className={css.text}>
            <Editor key={file.key} desk={desk} file={file} focused={focused} onTyping={(typing) => { onTyping(typing); if (typing) desk.enter(file); }} />
          </div>
        </>
      ) : file.phase === 'failed' ? <Failed desk={desk} file={file} name={name} /> : <Loading shape="block" onRetry={() => void desk.read(file)} />}
    </section>
  );
}

function Failed({ desk, file, name }: { desk: Desk; file: OpenFile; name: string }) {
  const act = useAct();
  const { actions } = useSession();
  /** The preview of the Files tab while it is open. `lazy` would remember for ever that it did not come once. */
  const [preview, setPreview] = useState<{ LookInto: typeof import('./LookInto.tsx').default } | null>(null);
  const error = file.error!;
  const reason = error.extra.reason as string | undefined;
  const close = <Button onClick={() => desk.remove(file)}>Close</Button>;
  if (reason === 'large' || reason === 'binary') {
    const files = file.root ? 'rfiles' : 'files';
    const look = async () => { const part = await late(import('./LookInto.tsx')); if (part) setPreview({ LookInto: part.default }); };
    const fetch = async () => { const part = await late(import('../../files/download.ts')); await part?.fetchFiles([{ path: file.path }], { pc: desk.pc, root: file.root, act }); };
    return (
      <>
        <Empty icon={IconFileOff} text={reason === 'large' ? `${name} has ${formatBytes(Number(error.extra.size ?? 0))}. The editor takes up to ${file.root ? '256 KB as root' : '2 MB'}.` : `${name} is no text.`}
          action={(
            <>
              {actions.has(`${files}.read`) && <Button kind="primary" onClick={look}>Look into it</Button>}
              {actions.has(`${files}.download`) && <Button onClick={fetch}>Download</Button>}
              {close}
            </>
          )} />
        {preview && <preview.LookInto pc={desk.pc} path={file.path} root={file.root} onClose={() => setPreview(null)} />}
      </>
    );
  }
  if (reason === 'permission' && !file.root && actions.has('rfiles.read')) return <Denied desk={desk} file={file} name={name} close={close} />;
  if (error.code === 'not_found') return <Empty icon={IconFileOff} text={`${name} is not on ${desk.pc} any more.`} action={<><Button onClick={() => desk.read(file)}>Look again</Button>{close}</>} />;
  return <ErrorState error={error} onRetry={() => void desk.read(file)} />;
}

function Denied({ desk, file, name, close }: { desk: Desk; file: OpenFile; name: string; close: React.ReactNode }) {
  const { root } = useSystem();
  return (
    <Empty icon={IconFileOff} text={`${name} does not belong to you, and you may not read it.`}
      action={<><Button onClick={() => { desk.remove(file); go([desk.pc, 'files', 'code', file.path, '', 'root']); }}>{`Open as ${root} on ${desk.pc}`}</Button>{close}</>} />
  );
}

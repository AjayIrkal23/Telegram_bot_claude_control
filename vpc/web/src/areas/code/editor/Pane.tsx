import { IconFileOff } from '@tabler/icons-react';
import { Button, Empty, ErrorState, formatBytes, go, Loading, useAct, useSession, useSystem } from '../../../core/index.ts';
import type { Ask, Typing } from '../types/page.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import { Editor } from './Editor.tsx';
import css from './editor.module.css';
import { Trouble } from './Trouble.tsx';

/** What an address that this page hands on looks like: `[pc, 'files', …]` of the Files tab. */
const inFiles = (pc: string, folder: string): string[] => [pc, 'files', 'at', folder];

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
      ) : file.phase === 'failed' ? <Failed desk={desk} file={file} name={name} folder={path.folder(file.path)} /> : <Loading shape="block" onRetry={() => void desk.read(file)} />}
    </section>
  );
}

function Failed({ desk, file, name, folder }: { desk: Desk; file: OpenFile; name: string; folder: string }) {
  const act = useAct();
  const { actions } = useSession();
  const error = file.error!;
  const reason = error.extra.reason as string | undefined;
  const close = <Button onClick={() => desk.remove(file)}>Close</Button>;
  if (reason === 'large' || reason === 'binary') {
    return (
      <Empty icon={IconFileOff} text={reason === 'large' ? `${name} has ${formatBytes(Number(error.extra.size ?? 0))}. The editor takes up to ${file.root ? '256 KB as root' : '2 MB'}.` : `${name} is no text.`}
        action={(
          <>
            <Button kind="primary" onClick={() => go(inFiles(desk.pc, folder))}>Look at it in Files</Button>
            {actions.has('files.download') && !file.root && <Button onClick={async () => { const { fetchFiles } = await import('../../files/download.ts'); await fetchFiles([{ path: file.path }], { pc: desk.pc, root: false, act }); }}>Download</Button>}
            {close}
          </>
        )} />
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
      action={<><Button onClick={() => { desk.remove(file); go([desk.pc, 'files', 'code', file.path, '', 'root']); }}>Open as {root}</Button>{close}</>} />
  );
}

import { IconFolderOff, IconLock, IconShieldHalf } from '@tabler/icons-react';
import { Button, Empty, ErrorState, usePc, useSession, useSystem, type VpcError } from '../../../core/index.ts';
import css from './browse.module.css';

/** A folder that does not open: one sentence, and what can be done about it. `onUp` is not there for a folder that has none above it. */
export function Blocked({ error, root, onRoot, onUp, onRetry }: { error: VpcError; root: boolean; onRoot?: () => void; onUp?: () => void; onRetry: () => void }) {
  const pc = usePc();
  const { root: word } = useSystem();
  const { actions } = useSession();
  const up = onUp && <Button onClick={onUp}>Open the folder above</Button>;
  if (error.extra.reason === 'permission') {
    return (
      <Empty icon={IconLock} text="You may not look into this folder." action={(
        <div className={css.ways}>
          {up}
          {!root && actions.has('rfiles.list') && <Button kind="primary" icon={IconShieldHalf} onClick={onRoot}>{`Open as ${word}`}</Button>}
        </div>
      )} />
    );
  }
  // The PC says "That is not a folder." with the same reason, for a path or a link that leads to a file.
  const file = /not a folder/.test(error.msg);
  if (error.extra.reason === 'gone') return <Empty icon={IconFolderOff} text={file ? error.msg : `This folder is not on ${pc.name} any more.`} action={up} />;
  return <ErrorState error={error} onRetry={onRetry} />;
}

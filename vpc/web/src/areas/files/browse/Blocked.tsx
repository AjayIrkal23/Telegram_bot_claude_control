import { IconFolderOff, IconLock, IconShieldHalf } from '@tabler/icons-react';
import { Button, Empty, ErrorState, usePc, useSession, useSystem, type VpcError } from '../../../core/index.ts';

/** A folder that does not open: one sentence, and what can be done about it. */
export function Blocked({ error, root, onRoot, onUp, onRetry }: { error: VpcError; root: boolean; onRoot: () => void; onUp: () => void; onRetry: () => void }) {
  const pc = usePc();
  const { root: word } = useSystem();
  const { actions } = useSession();
  if (error.extra.reason === 'permission') {
    return (
      <Empty icon={IconLock} text="You may not look into this folder." action={(
        <>
          <Button onClick={onUp}>Open the folder above</Button>
          {!root && actions.has('rfiles.list') && <Button kind="primary" icon={IconShieldHalf} onClick={onRoot}>{`Open as ${word}`}</Button>}
        </>
      )} />
    );
  }
  if (error.extra.reason === 'gone') return <Empty icon={IconFolderOff} text={`This folder is not on ${pc.name} any more.`} action={<Button onClick={onUp}>Open the folder above</Button>} />;
  return <ErrorState error={error} onRetry={onRetry} />;
}

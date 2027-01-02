import { IconExternalLink } from '@tabler/icons-react';
import { Button, formatWhen, openOutside, Row, usePc, useSession } from '../../../core/index.ts';
import { PathTail } from '../../files/browse/PathTail.tsx';
import css from '../claude.module.css';
import { useClear, useStopping } from '../hooks/useClaude.ts';
import { show } from '../lib/reach.ts';
import type { SessionRow } from '../types/claude.ts';

/** `folder`: another session has the same name, so its folder says which one this is. */
export function RunningRow({ row, folder, selected }: { row: SessionRow; folder: boolean; selected: boolean }) {
  const pc = usePc();
  const clear = useClear();
  const { state, actions } = useSession();
  const stopping = useStopping(row.key);
  const stands = row.dead ? 'ended' : stopping ? 'stopping…' : `since ${formatWhen(row.since)}`;
  const url = !row.dead && !stopping && row.url;
  const end = row.dead
    ? actions.has('claude.clear') && <Button disabled={state !== 'ready'} onClick={() => clear(row.key)}>Clear</Button>
    : url && <Button kind="plain" icon={IconExternalLink} label="Open in Claude" onClick={() => openOutside(url)} />;
  return (
    <Row title={row.label} note={folder ? <span className={css.lies} title={row.folder}><PathTail path={row.folder} /></span> : undefined}
      value={stands} selected={selected} onClick={() => show(pc.name, `session:${row.key}`)} end={end || undefined} />
  );
}

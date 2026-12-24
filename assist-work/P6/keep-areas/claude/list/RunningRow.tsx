import { IconExternalLink } from '@tabler/icons-react';
import { Button, formatWhen, openOutside, Row, useAct, usePc, useSession } from '../../../core/index.ts';
import { useDetail, useStopping } from '../hooks/useClaude.ts';
import { show } from '../lib/reach.ts';
import type { SessionRow } from '../types/claude.ts';

/** `folder`: another session has the same name, so its folder says which one this is. */
export function RunningRow({ row, folder, selected }: { row: SessionRow; folder: boolean; selected: boolean }) {
  const pc = usePc();
  const act = useAct();
  const { state } = useSession();
  const { detail } = useDetail(row.dead ? undefined : row.key);
  const stopping = useStopping(row.key);
  const stands = row.dead ? 'ended' : stopping ? 'stopping…' : detail?.since ? `since ${formatWhen(detail.since)}` : 'running';
  const url = !row.dead && !stopping && detail?.url;
  return (
    <Row title={row.label} note={folder ? row.folder : undefined} value={stands} selected={selected} onClick={() => show(pc.name, `session:${row.key}`)}
      end={row.dead ? <Button disabled={state !== 'ready'} onClick={() => act('claude.clear', { key: row.key })}>Clear</Button>
        : url ? <Button kind="plain" icon={IconExternalLink} label="Open in Claude" onClick={() => openOutside(url)} /> : undefined} />
  );
}

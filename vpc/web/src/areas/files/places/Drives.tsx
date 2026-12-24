import { IconDatabase, IconUsb } from '@tabler/icons-react';
import { useEffect, useRef } from 'react';
import { Empty, ErrorState, formatBytes, go, Loading, Row, Section, useAct, usePc, useSession, useTopic } from '../../../core/index.ts';
import browse from '../browse/browse.module.css';
import { pathTo } from '../lib/refs.ts';
import type { Drive } from '../types/files.ts';

/** Disks and sticks. One that is not open yet is opened by a tap, and its files follow when the PC says where they are. */
export function Drives() {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const { data, error } = useTopic<{ rows: Drive[] }>('drives');
  const waits = useRef<string | null>(null);
  const enter = (path: string) => go(pathTo(pc.name, { path }, false));
  useEffect(() => {
    const now = data?.rows.find(({ id }) => id === waits.current);
    if (now?.mounted_at) { waits.current = null; enter(now.mounted_at); }
  }, [data]);
  const open = async ({ id, mounted_at }: Drive) => {
    if (mounted_at) { enter(mounted_at); return; }
    waits.current = id;
    try { await act('drive.mount', { id }); } catch (failed) { waits.current = null; throw failed; }
  };
  return (
    <div className={browse.body} data-plain>
      <div className={browse.finder}>
        {!data ? (error ? <ErrorState error={error} /> : <Loading />) : !data.rows.length ? <Empty icon={IconUsb} text={`${pc.name} has no drives to show.`} /> : (
          <Section>
            {data.rows.map((drive) => (
              <Row key={drive.id} icon={drive.removable ? IconUsb : IconDatabase} title={drive.name || drive.id} value={formatBytes(drive.size)} note={drive.mounted_at ?? 'Not open'}
                absent={drive.locked ? 'It has a password. Open it at the PC.' : !drive.mounted_at && !actions.has('drive.mount') ? 'Not open' : null} onClick={() => open(drive)} />
            ))}
          </Section>
        )}
      </div>
    </div>
  );
}

import { IconDatabase, IconUsb } from '@tabler/icons-react';
import { useEffect, useRef } from 'react';
import { Empty, formatBytes, go, Row, Section, useAct, usePc, useSession } from '../../../core/index.ts';
import { Unread } from '../../overview/Unread.tsx';
import { useAsked } from '../../overview/useAsked.ts';
import browse from '../browse/browse.module.css';
import { Trouble } from '../browse/Trouble.tsx';
import { useAway } from '../hooks/useShut.ts';
import { pathTo } from '../lib/refs.ts';
import type { Drive } from '../types/files.ts';

/** Disks and sticks. One that is not open yet is opened by a tap, and its files follow when the PC says where they are. */
export function Drives() {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const { data: seen, error, again } = useAsked<{ rows: Drive[] }>('drives');
  const data = error?.code === 'locked' ? null : seen;            // nothing that was seen of its disks stays behind the lock
  const away = useAway();
  const waits = useRef<string | null>(null);
  const enter = (path: string) => go(pathTo(pc.name, { path }, false));
  // A password is typed on the page of the drives, as root and sealed; a PC that cannot do that has it opened at its desk.
  const unlocks = actions.has('drive.unlock');
  useEffect(() => {
    const now = data?.rows.find(({ id }) => id === waits.current);
    if (now?.mounted_at) { waits.current = null; enter(now.mounted_at); }
  }, [data]);
  const open = async ({ id, mounted_at, locked }: Drive) => {
    if (locked) { go([pc.name, 'settings', 'drives']); return; }
    if (mounted_at) { enter(mounted_at); return; }
    waits.current = id;
    try { await act('drive.mount', { id }); } catch (failed) { waits.current = null; throw failed; }
  };
  return (
    <>
      <div className={browse.body} data-plain data-away={(away && Boolean(data)) || undefined}>
        <div className={browse.finder}>
          {!data ? <Unread error={error} again={again} /> : !data.rows.length ? <Empty icon={IconUsb} text={`${pc.name} has no drives to show.`} /> : (
            <Section>
              {data.rows.map((drive) => (
                <Row key={drive.id} icon={drive.removable ? IconUsb : IconDatabase} title={drive.name || drive.id} value={formatBytes(drive.size)}
                  note={drive.locked ? (away ? 'Locked' : 'Locked. Tap to unlock it.') : drive.mounted_at ?? 'Not open'}
                  absent={drive.locked ? (unlocks ? null : 'It has a password. Open it at the PC.') : !drive.mounted_at && !actions.has('drive.mount') ? 'Not open' : null} onClick={() => open(drive)} />
              ))}
            </Section>
          )}
        </div>
      </div>
      {data && <Trouble away={away} error={error} onRetry={again} />}
    </>
  );
}

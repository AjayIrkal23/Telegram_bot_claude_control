import { IconAlertCircle, IconCircleCheck, IconLock } from '@tabler/icons-react';
import { Button, go, Row, Section, usePc, useSession, useTopic, type Job } from '../../core/index.ts';
import type { Identity, Live, Services, Slow, Updates } from '../system/types.ts';
import css from './overview.module.css';
import { findings } from './verdict.ts';

/** What needs him, or that nothing does. Before the unlock failed services and jobs are not read, and it says so. */
export function Verdict() {
  const pc = usePc();
  const { unlocked, caps } = useSession();
  const identity = useTopic<Identity>('identity');
  const slow = useTopic<Slow>('slow');
  const live = useTopic<Live>('live');
  const updates = useTopic<Updates>('updates');
  const failed = useTopic<Services>('services', { scope: 'system', state: 'failed', count: true }, { pause: !unlocked });
  const jobs = useTopic<{ rows: Job[] }>('jobs', {}, { pause: !unlocked });
  const guard = useTopic<{ state: string }>('guard', {}, { pause: !caps.face_guard });

  const temps = [...(slow.data?.temps ?? []), ...(live.data?.gpu ?? []).flatMap((gpu) => (gpu.temp_c === null ? [] : [{ label: gpu.name, c: gpu.temp_c }]))];
  const found = findings({
    reboot: identity.data?.reboot_required,
    failed: unlocked ? failed.data?.failed : undefined,
    disks: slow.data?.disks,
    temps,
    updates: updates.data ? updates.data.apt.length + updates.data.snap.length + updates.data.firmware.length : undefined,
    guard: caps.face_guard ? guard.data?.state : undefined,
    job: unlocked ? jobs.data?.rows.find((job) => job.state === 'running')?.title : undefined,
  });
  const needed = [identity, slow, updates, ...(unlocked ? [failed, jobs] : [])];
  const open = (to: string[]) => go([pc.name, ...to]);

  if (!found.length) {
    if (!unlocked) return <Section><Row icon={IconLock} title="Unlock to see everything" /></Section>;
    if (needed.some((topic) => topic.error)) return <Section><Row icon={IconAlertCircle} title={`Not everything of ${pc.name} could be read.`} /></Section>;
    const read = needed.every((topic) => topic.data);
    return <Section><Row icon={IconCircleCheck} title={read ? 'Nothing needs you.' : `Checking ${pc.name}…`} /></Section>;
  }
  if (found.length === 1) {
    return <Section><Row icon={IconAlertCircle} title={`1 thing needs you: ${found[0].text}`} onClick={() => open(found[0].to)} /></Section>;
  }
  return (
    <Section>
      <Row icon={IconAlertCircle} title={`${found.length} things need you`} />
      <div className={css.needs}>
        {found.map(({ text, to }) => <Button key={text} onClick={() => open(to)}>{text}</Button>)}
      </div>
    </Section>
  );
}

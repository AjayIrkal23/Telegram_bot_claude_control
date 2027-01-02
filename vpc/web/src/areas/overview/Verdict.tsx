import { Row, usePc, useSession, useTopic, type Job } from '../../core/index.ts';
import { heatsOf, waitingOf } from '../../core/pages/needs.ts';
import type { Identity, Live, Services, Slow, Updates } from '../system/types.ts';
import css from './overview.module.css';
import { useOpen } from './useOpen.ts';
import { findings } from './verdict.ts';

/** The one thing that comes first: what needs him, or that nothing does. Before the unlock failed services and jobs are not read, and it says so. */
export function Verdict() {
  const pc = usePc();
  const open = useOpen();
  const { unlocked, caps } = useSession();
  const identity = useTopic<Identity>('identity');
  const slow = useTopic<Slow>('slow');
  const live = useTopic<Live>('live');
  const updates = useTopic<Updates>('updates');
  const failed = useTopic<Services>('services', { scope: 'system', state: 'failed', count: true }, { pause: !unlocked });
  const jobs = useTopic<{ rows: Job[] }>('jobs', {}, { pause: !unlocked });
  const guard = useTopic<{ state: string }>('guard', {}, { pause: !caps.face_guard });

  const job = unlocked ? jobs.data?.rows.find((one) => one.state === 'running') : undefined;
  const found = findings({
    reboot: identity.data?.reboot_required,
    failed: unlocked ? failed.data?.failed : undefined,
    disks: slow.data?.disks,
    temps: heatsOf(slow.data?.temps, live.data?.gpu),
    ...waitingOf(updates.data),
    guard: caps.face_guard ? guard.data?.state : undefined,
    gnome: caps.gnome !== false,
    job: job?.title,
    progress: job?.progress,
  });
  const needed = [identity, slow, live, updates, ...(unlocked ? [failed, jobs] : []), ...(caps.face_guard ? [guard] : [])];
  const unread = `Not everything of ${pc.name} could be read.`;
  const broken = needed.some(({ error }) => error && error.code !== 'locked');       // "locked" stands from before the unlock, until the PC answers anew

  if (!found.length) {
    // Values from before a break in the line, or from the last visit, do not say what is so now.
    const read = needed.every((topic) => topic.data && !topic.stale);
    const said = !unlocked ? 'Unlock to see everything' : broken ? unread : read ? 'Nothing needs you.' : `Checking ${pc.name}…`;
    return <h1 className={css.head}>{said}</h1>;
  }
  const gap = broken && unlocked && <p className={css.unread}>{unread}</p>;
  if (found.length === 1) {
    const [{ text, note, to, warn }] = found;
    const words = <>1 thing needs you: {text.replace(/^A (?=[a-z])/, 'a ')}{note && <small> {note}</small>}</>;
    const go = open(to);
    return (
      <>
        <h1 className={css.head} data-warn={warn || undefined}>{go ? <button type="button" onClick={go}>{words}</button> : words}</h1>
        {gap}
      </>
    );
  }
  return (
    <>
      <h1 className={css.head}>{found.length} things need you</h1>
      {found.map(({ text, note, to, warn }) => <Row key={text} title={warn ? <span className={css.warn}>{text}</span> : text} value={note} onClick={open(to)} />)}
      {gap}
    </>
  );
}

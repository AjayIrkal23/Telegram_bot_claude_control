import { PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { getLinks } from '../state/app.ts';
import { useAllStates } from '../state/hooks.ts';
import { go, usePath } from '../state/nav.ts';
import css from './banners.module.css';

const PAGE_JOB = /\.(search|du)$/;

/** What a PC works on, in one line above the tabs; a tap opens Activity with all of them. */
export function JobStrip() {
  const states = useAllStates();
  const path = usePath();
  if (path[2] === 'activity') return null;
  const running = getLinks().flatMap((link) =>
    (states.get(link.pc.name)?.jobs ?? []).filter((job) => !PAGE_JOB.test(job.kind)).map((job) => ({ pc: link.pc, job })));
  const [first] = running;
  if (!first) return null;
  const { pc, job } = first;
  const more = running.length - 1;
  return (
    <PcScope pc={pc} style={{ '--done': `${(job.progress ?? 0) * 100}%` } as React.CSSProperties}>
      <button type="button" className={css.job} onClick={() => go([pc.name, 'settings', 'activity'])}>
        <PcBadge size={24} />
        <span data-cut><b>{job.title}{more > 0 && ` and ${more} more`}</b>{job.line && <small>{job.line}</small>}</span>
        {job.progress !== null && <span className={css.percent}>{Math.round(job.progress * 100)} %</span>}
      </button>
    </PcScope>
  );
}

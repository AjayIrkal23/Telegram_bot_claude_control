import type { CSSProperties } from 'react';
import { FileName } from '../kit/FileName.tsx';
import { PcScope } from '../kit/PcBadge.tsx';
import { getLinks } from '../state/app.ts';
import { useAllStates } from '../state/hooks.ts';
import { go, usePath } from '../state/nav.ts';
import css from './banners.module.css';

const PAGE_JOB = /\.(search|du)$/;

/** What a PC works on, above the tabs; a tap opens Activity with all of them. Home and Activity list it themselves. */
export function JobStrip() {
  const states = useAllStates();
  const path = usePath();
  if (!path.length || path[2] === 'activity') return null;
  const running = getLinks().flatMap((link) =>
    (states.get(link.pc.name)?.jobs ?? []).filter((job) => !PAGE_JOB.test(job.kind)).map((job) => ({ pc: link.pc, job })));
  const [first] = running;
  if (!first) return null;
  const { pc, job } = first;
  const more = running.length - 1;
  return (
    <PcScope pc={pc}>
      <button type="button" className={css.job} onClick={() => go([pc.name, 'settings', 'activity'])}>
        <p><b><span data-cut><FileName name={job.title} /></span> on {pc.name}{more > 0 && ` and ${more} more`}</b>{job.progress !== null && <span>{Math.round(job.progress * 100)} %</span>}</p>
        {job.progress !== null && <span className={css.done}><i style={{ '--done': `${job.progress * 100}%` } as CSSProperties} /></span>}
        {job.line && <small data-cut>{job.line}</small>}
      </button>
    </PcScope>
  );
}
